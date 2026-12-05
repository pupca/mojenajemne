"""Charges, payments and balances. All balance views go through this module."""

import datetime as dt
from collections import defaultdict

from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone

from core.dates import add_months, month_end, month_start
from leasing.models import ChargeRule, Lease

from .models import Charge, Payment


class LedgerError(Exception):
    pass


# --- Předpisy -----------------------------------------------------------------------------------


def generate_charges(lease: Lease, period: dt.date) -> tuple[list[Charge], int]:
    """Create the month's charges from the rules valid in it. Safe to repeat and run concurrently.

    Returns (charges for the period, number newly created).
    """
    period = month_start(period)
    if lease.status != Lease.Status.ACTIVE:
        raise LedgerError("Předpisy lze generovat jen pro aktivní smlouvu.")
    if period < month_start(lease.start_date) or (
        lease.end_date and period > month_start(lease.end_date)
    ):
        raise LedgerError("Období leží mimo dobu trvání smlouvy.")

    rules = ChargeRule.objects.filter(lease=lease, valid_from__lte=month_end(period)).exclude(
        valid_to__lt=period
    )
    created = 0
    charges = []
    for rule in rules:
        try:
            with transaction.atomic():
                charge, was_created = Charge.objects.get_or_create(
                    rule=rule,
                    period=period,
                    defaults={
                        "organization_id": lease.organization_id,
                        "lease": lease,
                        "kind": rule.kind,
                        "label": rule.label,
                        "due_date": lease.charge_due_date(period),
                        "amount": rule.amount,
                    },
                )
        except IntegrityError:
            # A concurrent run created it between our SELECT and INSERT.
            charge, was_created = Charge.objects.get(rule=rule, period=period), False
        created += was_created
        charges.append(charge)
    return charges, created


def generate_due(organization_id: int | None, today: dt.date) -> int:
    """Daily job: issue every month that should be issued by today (see Lease.periods_to_issue).

    On the 1st this issues the current month and, for leases paid in advance, the next one.
    Safe to repeat: a missed day is caught up by the next run.
    """
    leases = Lease.objects.filter(
        status=Lease.Status.ACTIVE, start_date__lte=month_end(add_months(today, 1))
    ).exclude(end_date__lt=month_start(today))
    if organization_id:
        leases = leases.filter(organization_id=organization_id)
    return sum(
        generate_charges(lease, period)[1]
        for lease in leases
        for period in lease.periods_to_issue(today)
    )


def generate_for_organization(organization_id: int | None, period: dt.date) -> int:
    leases = Lease.objects.filter(status=Lease.Status.ACTIVE, start_date__lte=month_end(period))
    leases = leases.exclude(end_date__lt=month_start(period))
    if organization_id:
        leases = leases.filter(organization_id=organization_id)
    return sum(generate_charges(lease, period)[1] for lease in leases)


# --- Platby -------------------------------------------------------------------------------------


@transaction.atomic
def cancel_payment(payment: Payment, reason: str, user=None) -> Payment:
    if not reason.strip():
        raise LedgerError("Uveď důvod storna.")
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.cancelled_at:
        raise LedgerError("Platba už je stornovaná.")
    payment.cancelled_at = timezone.now()
    payment.cancelled_by = user
    payment.cancel_reason = reason.strip()
    payment.save(update_fields=["cancelled_at", "cancelled_by", "cancel_reason"])
    return payment


# --- Saldo --------------------------------------------------------------------------------------
#
# The balance is deliberately simple: everything charged minus everything paid. A payment is not
# tied to a specific charge. For the monthly history, payments are applied to the oldest months
# first, only to show which months are covered.


def _charges(lease: Lease, as_of: dt.date | None):
    charges = Charge.objects.filter(lease=lease)
    if as_of:
        # A month paid in advance is due (and owed) before the month itself starts.
        charges = charges.filter(Q(period__lte=as_of) | Q(due_date__lte=as_of))
    return charges


def _payments(lease: Lease, as_of: dt.date | None):
    payments = Payment.objects.filter(lease=lease, cancelled_at__isnull=True)
    if as_of:
        payments = payments.filter(received_on__lte=as_of)
    return payments


def lease_balance(lease: Lease, as_of: dt.date | None = None, today: dt.date | None = None):
    """Totals for the lease. `balance` > 0 is debt, < 0 is credit."""
    today = today or timezone.localdate()
    reference = as_of or today
    charges = _charges(lease, as_of)
    charged = charges.aggregate(s=Sum("amount"))["s"] or 0
    paid = _payments(lease, as_of).aggregate(s=Sum("amount"))["s"] or 0
    due_by_now = charges.filter(due_date__lt=reference).aggregate(s=Sum("amount"))["s"] or 0
    balance = charged - paid
    history = monthly_history(lease, as_of=as_of, today=reference)
    next_due = next(
        (
            {"date": row["due_date"], "amount": row["remaining"]}
            for row in sorted(history, key=lambda r: r["due_date"])
            if row["remaining"] and row["due_date"] >= reference
        ),
        None,
    )
    return {
        "as_of": as_of,
        "charged": charged,
        "paid": paid,
        "balance": balance,
        "outstanding": max(balance, 0),
        "credit": max(-balance, 0),
        "overdue": max(due_by_now - paid, 0),
        "next_due": next_due,
        "history": history,
    }


def balances_by_lease(lease_ids, today: dt.date | None = None) -> dict[int, dict]:
    """Outstanding and overdue amount per lease in three grouped queries (for lists).

    Same rules as `lease_balance`: charges minus non-cancelled payments; overdue counts
    charges due before today.
    """
    today = today or timezone.localdate()
    ids = list(lease_ids)
    charged = dict(
        Charge.objects.filter(lease_id__in=ids)
        .values_list("lease_id")
        .annotate(s=Sum("amount"))
        .values_list("lease_id", "s")
    )
    due = dict(
        Charge.objects.filter(lease_id__in=ids, due_date__lt=today)
        .values_list("lease_id")
        .annotate(s=Sum("amount"))
        .values_list("lease_id", "s")
    )
    paid = dict(
        Payment.objects.filter(lease_id__in=ids, cancelled_at__isnull=True)
        .values_list("lease_id")
        .annotate(s=Sum("amount"))
        .values_list("lease_id", "s")
    )
    result = {}
    for lease_id in ids:
        balance = charged.get(lease_id, 0) - paid.get(lease_id, 0)
        result[lease_id] = {
            "outstanding": max(balance, 0),
            "credit": max(-balance, 0),
            "overdue": max(due.get(lease_id, 0) - paid.get(lease_id, 0), 0),
        }
    return result


def _status(charged: int, paid: int, due_date: dt.date, today: dt.date) -> str:
    if paid >= charged:
        return "paid"
    if due_date < today:
        return "overdue" if paid == 0 else "partially_paid_overdue"
    return "partially_paid" if paid else "due"


def monthly_history(
    lease: Lease, as_of: dt.date | None = None, today: dt.date | None = None
) -> list[dict]:
    """Per month: charges and how much of the total paid covers it (oldest first), newest first."""
    today = today or timezone.localdate()
    rows: dict[dt.date, dict] = {}
    for charge in _charges(lease, as_of).order_by("due_date", "pk"):
        key = charge.period or month_start(charge.due_date)
        row = rows.setdefault(
            key, {"period": key, "charged": 0, "due_date": charge.due_date, "items": []}
        )
        row["charged"] += charge.amount
        row["due_date"] = min(row["due_date"], charge.due_date)
        row["items"].append(
            {"id": charge.pk, "kind": charge.kind, "label": charge.label, "amount": charge.amount}
        )
    order = {"opening_balance": 0, "rent": 1, "extra_rent": 2, "advance": 3}
    for row in rows.values():
        row["items"].sort(key=lambda item: order.get(item["kind"], 9))
    pool = _payments(lease, as_of).aggregate(s=Sum("amount"))["s"] or 0
    for key in sorted(rows):
        row = rows[key]
        row["paid"] = min(pool, row["charged"])
        pool -= row["paid"]
        row["remaining"] = row["charged"] - row["paid"]
        row["status"] = _status(row["charged"], row["paid"], row["due_date"], today)
    return [rows[key] for key in sorted(rows, reverse=True)]


def income_by_month(organization_id: int, start: dt.date, end: dt.date) -> list[dict]:
    """Payments grouped by the month they were received (cash view)."""
    months: dict[dt.date, int] = defaultdict(int)
    payments = Payment.objects.filter(
        organization_id=organization_id,
        cancelled_at__isnull=True,
        received_on__gte=start,
        received_on__lte=end,
    )
    for payment in payments:
        months[month_start(payment.received_on)] += payment.amount
    return [{"month": month, "received": amount} for month, amount in sorted(months.items())]
