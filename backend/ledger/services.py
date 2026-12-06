"""Charges, payments and balances. All balance views go through this module."""

import datetime as dt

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


def issue_due(lease: Lease, today: dt.date | None = None) -> int:
    """Issue what should already exist for one lease (as the daily job would), right after it is
    created, activated or given a rule, so a new lease does not wait for the next run. A lease
    from 1 December created on 6 December gets December and January. Idempotent."""
    if lease.status != Lease.Status.ACTIVE:
        return 0
    today = today or timezone.localdate()
    return sum(generate_charges(lease, period)[1] for period in lease.periods_to_issue(today))


def _start_periods(lease: Lease, today: dt.date, past: bool) -> list[dt.date]:
    """Months issued when the lease starts: what the daily job issues by today (this month and
    the next) and, with `past`, every earlier month since the lease began."""
    due = lease.periods_to_issue(today)
    if not past or not due:
        return due
    periods, period = [], month_start(lease.start_date)
    while period <= due[-1]:
        periods.append(period)
        period = add_months(period, 1)
    return periods


def start_preview(lease: Lease, today: dt.date | None = None) -> list[dict]:
    """The charges that starting the lease today issues right away, month by month. Months
    before the current one are marked `past`: the manager may leave them out (a lease moved
    into the app that was paid elsewhere)."""
    today = today or timezone.localdate()
    months = []
    for period in _start_periods(lease, today, past=True):
        rules = ChargeRule.objects.filter(lease=lease, valid_from__lte=month_end(period)).exclude(
            valid_to__lt=period
        )
        items = [{"label": r.label, "amount": r.amount} for r in rules]
        if items:
            months.append(
                {
                    "period": period,
                    "due_date": lease.charge_due_date(period),
                    "amount": sum(i["amount"] for i in items),
                    "past": period < month_start(today),
                    "items": items,
                }
            )
    return months


@transaction.atomic
def start_lease(lease: Lease, today: dt.date | None = None, past: bool = True) -> int:
    """A draft becomes active: from now on it has charges. Issues every month since the lease
    began up to the next one (`past=False`: only this month and the next, as the daily job
    would) and returns how many charges were created."""
    today = today or timezone.localdate()
    lease = Lease.objects.select_for_update().get(pk=lease.pk)
    if lease.status != Lease.Status.DRAFT:
        raise LedgerError(
            "Nájem už běží." if lease.status == Lease.Status.ACTIVE else "Smlouva je ukončená."
        )
    lease.status = Lease.Status.ACTIVE
    lease.save(update_fields=["status"])
    return sum(generate_charges(lease, p)[1] for p in _start_periods(lease, today, past))


def generate_due(organization_id: int | None, today: dt.date) -> int:
    """Daily job: issue every month that should be issued by today (see Lease.periods_to_issue).

    On the 1st this issues the current month and, for leases paid in advance, the next one.
    Safe to repeat: a missed day is caught up by the next run.
    """
    leases = Lease.objects.filter(
        status=Lease.Status.ACTIVE,
        start_date__lte=month_end(add_months(today, 1)),
        organization__suspended_at__isnull=True,  # Pozastavená (#91).
    ).exclude(end_date__lt=month_start(today))
    if organization_id:
        leases = leases.filter(organization_id=organization_id)
    return sum(
        generate_charges(lease, period)[1]
        for lease in leases
        for period in lease.periods_to_issue(today)
    )


def generate_for_organization(organization_id: int | None, period: dt.date) -> int:
    leases = Lease.objects.filter(
        status=Lease.Status.ACTIVE,
        start_date__lte=month_end(period),
        organization__suspended_at__isnull=True,
    )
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
    _return_to_bank_queue(payment)
    return payment


def _return_to_bank_queue(payment: Payment) -> None:
    """A cancelled bank payment: its notice waits in the queue again, to credit it elsewhere."""
    tx = getattr(payment, "bank_transaction", None)
    if tx is None:
        return
    label = f"{payment.lease.property.name} ({payment.lease.tenant_names})" if payment.lease else ""
    tx.status = "review"
    tx.payment = None
    tx.auto = False
    tx.suggested_lease = None
    tx.decided_at, tx.decided_by = None, None
    tx.reason = f"Přiřazení ke smlouvě {label} bylo zrušeno: {payment.cancel_reason}"[:300]
    tx.save(
        update_fields=[
            "status",
            "payment",
            "auto",
            "suggested_lease",
            "decided_at",
            "decided_by",
            "reason",
        ]
    )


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
