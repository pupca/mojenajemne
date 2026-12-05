"""Manager's home screen: the month in numbers and a worklist sorted by urgency.

Everything is computed from charges, payments, leases and properties of one organization.
The worklist always reflects today; the numbers belong to the selected month.
"""

import datetime as dt

from django.db.models import Q, Sum

from core.dates import month_end
from leasing.models import Amendment, ChargeRule, Lease, Property

from .models import Charge, Payment
from .services import balances_by_lease, monthly_history

ENDING_WITHIN = dt.timedelta(days=60)
STARTING_WITHIN = dt.timedelta(days=30)
AMENDMENT_WITHIN = dt.timedelta(days=60)
RECENT_PAYMENTS = 5

# Lower sorts first.
ORDER = {
    "overdue": 0,
    "no_charges": 1,
    "due": 2,
    "ending": 3,
    "starting": 4,
    "amendment": 5,
    "vacant": 6,
}


def _is_current(lease: Lease, today: dt.date) -> bool:
    return (
        lease.status == Lease.Status.ACTIVE
        and lease.start_date <= today
        and (lease.end_date is None or lease.end_date >= today)
    )


def _tenants(lease: Lease) -> list[dict]:
    return [{"id": t.id, "name": t.name} for t in sorted(lease.tenants.all(), key=lambda t: t.id)]


def _item(kind: str, prop: Property, lease: Lease | None = None, **extra) -> dict:
    return {
        "kind": kind,
        "property": prop.id,
        "property_name": prop.name,
        "address": prop.address,
        "lease": lease.id if lease else None,
        "tenants": _tenants(lease) if lease else [],
        "amount": None,
        "date": None,
        "days": None,
        "label": "",
        **extra,
    }


def month_totals(organization_id: int, month: dt.date) -> dict:
    """Expected for the month and received during it (cash view).

    Expected is what is charged for the month, plus what the rules plan for active leases
    whose charges for that month are not issued yet (the daily job issues them later).
    """
    end = month_end(month)
    charges = Charge.objects.filter(organization_id=organization_id).filter(
        Q(period=month) | Q(period__isnull=True, due_date__gte=month, due_date__lte=end)
    )
    issued = charges.aggregate(s=Sum("amount"))["s"] or 0
    planned = (
        ChargeRule.objects.filter(
            organization_id=organization_id,
            lease__status=Lease.Status.ACTIVE,
            lease__start_date__lte=end,
            valid_from__lte=end,
        )
        .filter(Q(lease__end_date__isnull=True) | Q(lease__end_date__gte=month))
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=month))
        .exclude(lease__in=charges.filter(period=month).values("lease"))
        .aggregate(s=Sum("amount"))["s"]
        or 0
    )
    received = (
        Payment.objects.filter(
            organization_id=organization_id,
            cancelled_at__isnull=True,
            received_on__gte=month,
            received_on__lte=end,
        ).aggregate(s=Sum("amount"))["s"]
        or 0
    )
    return {"expected": issued + planned, "planned": planned, "received": received}


def overview(organization_id: int, month: dt.date, today: dt.date) -> dict:
    leases = list(
        Lease.objects.filter(organization_id=organization_id)
        .exclude(status=Lease.Status.DRAFT)
        .select_related("property")
        .prefetch_related("tenants")
    )
    properties = list(
        Property.objects.filter(organization_id=organization_id).prefetch_related("photos")
    )
    current = [lease for lease in leases if _is_current(lease, today)]
    occupied = {lease.property_id for lease in current}
    balances = balances_by_lease([lease.id for lease in leases], today)

    items: list[dict] = []
    overdue_total = 0
    overdue_leases = 0
    for lease in leases:
        b = balances[lease.id]
        if b["overdue"]:
            overdue_total += b["overdue"]
            overdue_leases += 1
            oldest = min(
                (
                    row["due_date"]
                    for row in monthly_history(lease, today=today)
                    if row["status"] in ("overdue", "partially_paid_overdue")
                ),
                default=None,
            )
            items.append(
                _item(
                    "overdue",
                    lease.property,
                    lease,
                    amount=b["overdue"],
                    date=oldest,
                    days=(today - oldest).days if oldest else None,
                )
            )
        elif b["outstanding"] and lease in current:
            history = monthly_history(lease, today=today)
            upcoming = min((r["due_date"] for r in history if r["remaining"]), default=None)
            items.append(
                _item("due", lease.property, lease, amount=b["outstanding"], date=upcoming)
            )

    # Current leases whose rules apply this month but have no charge issued for it yet.
    this_month = today.replace(day=1)
    charged = set(
        Charge.objects.filter(
            organization_id=organization_id, period=this_month, lease__in=current
        ).values_list("lease_id", flat=True)
    )
    with_rules = set(
        ChargeRule.objects.filter(lease__in=current, valid_from__lte=month_end(this_month))
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=this_month))
        .values_list("lease_id", flat=True)
    )
    for lease in current:
        if lease.id in with_rules and lease.id not in charged:
            items.append(_item("no_charges", lease.property, lease, date=this_month))

    for lease in leases:
        if lease.status != Lease.Status.ACTIVE:
            continue
        if lease.end_date and today <= lease.end_date <= today + ENDING_WITHIN:
            items.append(_item("ending", lease.property, lease, date=lease.end_date))
        if today < lease.start_date <= today + STARTING_WITHIN:
            items.append(_item("starting", lease.property, lease, date=lease.start_date))

    amendments = Amendment.objects.filter(
        organization_id=organization_id,
        status=Amendment.Status.CONFIRMED,
        effective_from__gt=today,
        effective_from__lte=today + AMENDMENT_WITHIN,
    ).select_related("lease__property")
    for amendment in amendments.prefetch_related("lease__tenants"):
        items.append(
            _item(
                "amendment",
                amendment.lease.property,
                amendment.lease,
                date=amendment.effective_from,
                label=amendment.label,
            )
        )

    # A property with a signed future lease is already handled by its "starting" item.
    upcoming_starts = {
        lease.property_id
        for lease in leases
        if lease.status == Lease.Status.ACTIVE and lease.start_date > today
    }
    for prop in properties:
        if (
            prop.status == Property.Status.ACTIVE
            and prop.id not in occupied
            and prop.id not in upcoming_starts
        ):
            items.append(
                _item("vacant", prop, amount=prop.asking_rent, photo_count=len(prop.photos.all()))
            )

    items.sort(
        key=lambda i: (
            ORDER[i["kind"]],
            -(i["amount"] or 0) if i["kind"] == "overdue" else 0,
            i["date"] or dt.date.max,
            i["property_name"],
        )
    )

    payments = (
        Payment.objects.filter(organization_id=organization_id, cancelled_at__isnull=True)
        .select_related("lease__property")
        .prefetch_related("lease__tenants")
        .order_by("-received_on", "-id")[:RECENT_PAYMENTS]
    )
    active_properties = [p for p in properties if p.status == Property.Status.ACTIVE]
    return {
        "month": month,
        **month_totals(organization_id, month),
        "overdue": overdue_total,
        "overdue_leases": overdue_leases,
        "active_leases": len(current),
        "properties": len(active_properties),
        "occupied": len([p for p in active_properties if p.id in occupied]),
        "vacant": len([p for p in active_properties if p.id not in occupied]),
        "worklist": items,
        "recent_payments": [
            {
                "id": p.id,
                "received_on": p.received_on,
                "amount": p.amount,
                "lease": p.lease_id,
                "property_name": p.lease.property.name,
                "tenant_names": p.lease.tenant_names,
            }
            for p in payments
        ],
    }
