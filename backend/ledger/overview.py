"""Manager's home screen: the month in numbers and a worklist sorted by urgency.

Everything is computed from charges, payments, leases and properties of one organization.
The worklist always reflects today; the numbers belong to the selected month.
"""

import datetime as dt

from django.db.models import Sum
from django.utils import timezone

from core.dates import add_months, month_end, month_start
from leasing.models import Amendment, ChargeRule, Lease, LeaseDocument, Property
from signing.models import SignatureRequest, Signer

from .models import Charge, Deposit, Payment
from .services import balances_by_lease, monthly_history

ENDING_WITHIN = dt.timedelta(days=60)
STARTING_WITHIN = dt.timedelta(days=30)
AMENDMENT_WITHIN = dt.timedelta(days=60)
RECENT_PAYMENTS = 5

# Lower sorts first.
ORDER = {
    "overdue": 0,
    "sign_me": 1,
    "no_charges": 2,
    "deposit": 2.5,
    "reminder": 2.7,
    "due": 3,
    "unsigned": 4,
    "awaiting_tenant": 5,
    "ending": 6,
    "starting": 7,
    "amendment": 8,
    "vacant": 9,
}

# Documents that should end up signed by both parties.
SIGNED_KINDS = (LeaseDocument.Kind.CONTRACT, LeaseDocument.Kind.AMENDMENT)


def _is_current(lease: Lease, today: dt.date) -> bool:
    return (
        lease.status == Lease.Status.ACTIVE
        and lease.start_date <= today
        and (lease.end_date is None or lease.end_date >= today)
    )


def _tenant(lease: Lease) -> dict:
    return {"id": lease.tenant_id, "name": lease.tenant.name}


def _item(kind: str, prop: Property, lease: Lease | None = None, **extra) -> dict:
    return {
        "kind": kind,
        "property": prop.id,
        "property_name": prop.name,
        "address": prop.address,
        "lease": lease.id if lease else None,
        "tenant": _tenant(lease) if lease else None,
        "amount": None,
        "date": None,
        "days": None,
        "label": "",
        **extra,
    }


def _rule_amount(rules: list[ChargeRule], period: dt.date) -> int:
    end = month_end(period)
    return sum(
        r.amount
        for r in rules
        if r.valid_from <= end and (r.valid_to is None or r.valid_to >= period)
    )


def month_totals(organization_id, month: dt.date, today: dt.date | None = None) -> dict:
    """What should come in during the month and what did (cash view).

    Expected is the issued charges due in the month, split by the month they are for (with
    payment in advance, December expects the rent for January). Drafts have no charges, so they
    do not count. `missing` is what active leases should already have issued for the month by
    today (see Lease.periods_to_issue) but do not: a warning that the daily job is behind.
    """
    today = today or timezone.localdate()
    end = month_end(month)
    charges = Charge.objects.filter(
        organization_id=organization_id, due_date__gte=month, due_date__lte=end
    )
    by_period = [
        {"period": row["period"], "amount": row["s"]}
        for row in charges.values("period").annotate(s=Sum("amount")).order_by("period")
    ]
    leases = (
        Lease.objects.filter(
            organization_id=organization_id,
            status=Lease.Status.ACTIVE,
            start_date__lte=month_end(add_months(month, 1)),
        )
        .exclude(end_date__lt=month)
        .prefetch_related("charge_rules")
    )
    issued_periods = set(
        Charge.objects.filter(lease__in=leases, period__isnull=False).values_list(
            "lease_id", "period"
        )
    )
    latest = add_months(month_start(today), 1)  # issued on the 1st of the month before
    missing, missing_leases = 0, set()
    for lease in leases:
        rules = list(lease.charge_rules.all())
        last = month_start(lease.end_date) if lease.end_date else None
        for period in (month, add_months(month, 1)):
            if period < month_start(lease.start_date) or (last and period > last):
                continue
            if period > latest or (lease.id, period) in issued_periods:
                continue
            if month <= lease.charge_due_date(period) <= end and (
                amount := _rule_amount(rules, period)
            ):
                missing += amount
                missing_leases.add(lease.id)
    received = (
        Payment.objects.filter(
            organization_id=organization_id,
            cancelled_at__isnull=True,
            received_on__gte=month,
            received_on__lte=end,
        ).aggregate(s=Sum("amount"))["s"]
        or 0
    )
    return {
        "expected": sum(row["amount"] for row in by_period),
        "expected_by_period": by_period,
        "missing": missing,
        "missing_leases": len(missing_leases),
        "received": received,
    }


def _document_items(organization_id: int, user, today: dt.date) -> list[dict]:
    """Documents waiting for the manager's signature, for the tenant's, or not signed at all."""
    items = []
    pending = (
        SignatureRequest.objects.filter(
            organization_id=organization_id, status=SignatureRequest.Status.PENDING
        )
        .select_related("document__lease__property")
        .prefetch_related("signers")
        .select_related("document__lease__tenant")
    )
    for request in pending:
        document = request.document
        signers = [s for s in request.signers.all() if s.status == Signer.Status.PENDING]
        mine = any(s.role == Signer.Role.LANDLORD and s.user_id == user.pk for s in signers)
        tenant = next(
            (s for s in signers if s.role in (Signer.Role.TENANT, Signer.Role.CO_TENANT)), None
        )
        extra = {"document": document.id, "label": document.title}
        if mine:
            items.append(_item("sign_me", document.lease.property, document.lease, **extra))
        elif tenant:
            sent = (tenant.notified_at or request.created_at).date()
            items.append(
                _item(
                    "awaiting_tenant",
                    document.lease.property,
                    document.lease,
                    date=sent,
                    days=(today - sent).days,
                    **extra,
                )
            )
    unsigned = (
        LeaseDocument.objects.filter(organization_id=organization_id, kind__in=SIGNED_KINDS)
        .exclude(lease__status=Lease.Status.DRAFT)
        .exclude(
            signature_requests__status__in=[
                SignatureRequest.Status.PENDING,
                SignatureRequest.Status.COMPLETED,
            ]
        )
        .select_related("lease__property")
        .select_related("lease__tenant")
        .distinct()
    )
    for document in unsigned:
        declined = document.signature_requests.filter(
            status=SignatureRequest.Status.DECLINED
        ).exists()
        items.append(
            _item(
                "unsigned",
                document.lease.property,
                document.lease,
                document=document.id,
                label=document.title,
                declined=declined,
                pdf=document.extension == "pdf",
            )
        )
    return items


def overview(organization_id: int, month: dt.date, today: dt.date, user=None) -> dict:
    leases = list(
        Lease.objects.filter(organization_id=organization_id)
        .exclude(status=Lease.Status.DRAFT)
        .select_related("property")
        .select_related("tenant")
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

    # Unpaid deposits of signed leases that are not over yet (#42).
    deposits = Deposit.objects.filter(
        organization_id=organization_id, received_on__isnull=True, lease__in=leases
    )
    by_lease = {lease.id: lease for lease in leases}
    for deposit in deposits:
        lease = by_lease[deposit.lease_id]
        if lease.end_date and lease.end_date < today:
            continue
        due = deposit.due_date
        items.append(
            _item(
                "deposit",
                lease.property,
                lease,
                amount=deposit.amount,
                date=due,
                days=(today - due).days if due and due < today else None,
            )
        )

    # Reminders waiting for a manager (#44): to approve, failed or with an unclear outcome.
    from notifications.models import Reminder

    open_reminders = Reminder.objects.filter(
        organization_id=organization_id, status__in=["proposed", "sending", "failed"]
    ).select_related("lease__property", "lease__tenant")
    for reminder in open_reminders:
        items.append(
            _item(
                "reminder",
                reminder.lease.property,
                reminder.lease,
                amount=reminder.overdue,
                date=reminder.oldest_due,
                label=reminder.get_status_display(),
            )
        )

    # Months that should be issued by today (with payment in advance also next month) but
    # are not, although the lease has rules for them.
    active = [lease for lease in leases if lease.status == Lease.Status.ACTIVE]
    charged = set(
        Charge.objects.filter(lease__in=active, period__isnull=False).values_list(
            "lease_id", "period"
        )
    )
    rules_by_lease: dict[int, list[ChargeRule]] = {}
    for rule in ChargeRule.objects.filter(lease__in=active):
        rules_by_lease.setdefault(rule.lease_id, []).append(rule)
    for lease in active:
        for period in lease.periods_to_issue(today):
            if (lease.id, period) not in charged and _rule_amount(
                rules_by_lease.get(lease.id, []), period
            ):
                items.append(_item("no_charges", lease.property, lease, date=period))
                break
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
    for amendment in amendments.select_related("lease__tenant"):
        items.append(
            _item(
                "amendment",
                amendment.lease.property,
                amendment.lease,
                date=amendment.effective_from,
                label=amendment.label,
            )
        )

    if user is not None:
        items.extend(_document_items(organization_id, user, today))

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
        .select_related("lease__tenant")
        .order_by("-received_on", "-id")[:RECENT_PAYMENTS]
    )
    active_properties = [p for p in properties if p.status == Property.Status.ACTIVE]
    return {
        "month": month,
        **month_totals(organization_id, month, today),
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
