"""Amendments: preview their effect and apply them atomically."""

import datetime as dt
from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from core.dates import month_end, month_start

from .models import Amendment, AmendmentChange, ChargeRule


class AmendmentError(Exception):
    pass


@dataclass
class PlannedChange:
    item_key: str
    label: str
    old_amount: int | None
    new_amount: int
    valid_from: dt.date
    valid_to: dt.date | None


def _rule_at(lease, item_key: str, day: dt.date) -> ChargeRule | None:
    return (
        ChargeRule.objects.filter(lease=lease, item_key=item_key, valid_from__lte=day)
        .exclude(valid_to__lt=day)
        .first()
    )


def preview(amendment: Amendment) -> dict:
    """What the amendment changes, the monthly total before and after, and issued charges hit."""
    from ledger.models import Charge

    lease = amendment.lease
    start = amendment.effective_from
    planned: list[PlannedChange] = []
    for change in amendment.changes.all():
        current = _rule_at(lease, change.item_key, start)
        planned.append(
            PlannedChange(
                item_key=change.item_key,
                label=change.label or (current.label if current else change.item_key),
                old_amount=current.amount if current else None,
                new_amount=change.amount,
                valid_from=start,
                valid_to=change.valid_to,
            )
        )

    month = month_start(start)
    rules_now = ChargeRule.objects.filter(lease=lease, valid_from__lte=month_end(month)).exclude(
        valid_to__lt=month
    )
    total_before = sum(r.amount for r in rules_now)
    changed_keys = {p.item_key for p in planned}
    total_after = sum(r.amount for r in rules_now if r.item_key not in changed_keys) + sum(
        p.new_amount for p in planned
    )
    issued = Charge.objects.filter(
        lease=lease, rule__item_key__in=changed_keys, period__gte=month
    ).order_by("period")
    mid_month = start.day != 1
    return {
        "effective_from": start,
        "changes": [p.__dict__ for p in planned],
        "monthly_total_before": total_before,
        "monthly_total_after": total_after,
        "affected_issued_charges": [
            {"id": c.pk, "label": c.label, "period": c.period, "amount": c.amount} for c in issued
        ],
        "warnings": (
            ["Účinnost připadá doprostřed měsíce. Ověř částku za přechodný měsíc."]
            if mid_month
            else []
        ),
    }


@transaction.atomic
def confirm(amendment: Amendment) -> Amendment:
    """Apply the amendment once. A repeated call is a no-op."""
    from ledger.models import Charge

    amendment = Amendment.objects.select_for_update().get(pk=amendment.pk)
    if amendment.status == Amendment.Status.CONFIRMED:
        return amendment

    lease = amendment.lease
    start = amendment.effective_from
    changes = list(amendment.changes.all())
    if not changes:
        raise AmendmentError("Dodatek neobsahuje žádnou změnu.")

    keys = [c.item_key for c in changes]
    if Charge.objects.filter(
        lease=lease, rule__item_key__in=keys, period__gte=month_start(start)
    ).exists():
        # Corrections for already issued charges are a later step of the roadmap.
        raise AmendmentError(
            "Dodatek mění už vystavené předpisy. Korekce zatím nejsou podporované, "
            "zvol pozdější účinnost."
        )

    for change in changes:
        current = _rule_at(lease, change.item_key, start)
        if change.kind == AmendmentChange.Kind.SET_AMOUNT:
            if current is None:
                raise AmendmentError(f"Položka {change.item_key} k datu účinnosti neexistuje.")
            following_end = current.valid_to
            if current.valid_from == start:
                raise AmendmentError(f"Položka {change.item_key} už má změnu ke stejnému datu.")
            current.valid_to = start - dt.timedelta(days=1)
            current.save(update_fields=["valid_to"])
            ChargeRule.objects.create(
                organization=lease.organization,
                lease=lease,
                item_key=current.item_key,
                kind=current.kind,
                label=change.label or current.label,
                property=current.property,
                amount=change.amount,
                valid_from=start,
                valid_to=change.valid_to or following_end,
                amendment=amendment,
            )
        else:
            if current is not None:
                raise AmendmentError(f"Položka {change.item_key} už k datu účinnosti existuje.")
            if change.property and change.property.organization_id != lease.organization_id:
                raise AmendmentError("Nemovitost patří jiné organizaci.")
            ChargeRule.objects.create(
                organization=lease.organization,
                lease=lease,
                item_key=change.item_key,
                kind=change.charge_kind or ChargeRule.Kind.EXTRA_RENT,
                label=change.label or change.item_key,
                property=change.property,
                amount=change.amount,
                valid_from=start,
                valid_to=change.valid_to,
                amendment=amendment,
            )

    amendment.status = Amendment.Status.CONFIRMED
    amendment.confirmed_at = timezone.now()
    amendment.save(update_fields=["status", "confirmed_at"])
    return amendment


# Lease edits -------------------------------------------------------------------------------


class LeaseChangeError(Exception):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field


def lease_locks(lease) -> dict[str, str]:
    """Why the start (and property) cannot change or the lease cannot be deleted; "" = allowed.
    Once money was charged or paid, the lease is history: it can only be ended."""
    from ledger.models import Charge, Deposit, Payment

    money = (
        Charge.objects.filter(lease=lease).exists() or Payment.objects.filter(lease=lease).exists()
    )
    confirmed = lease.amendments.filter(status=Amendment.Status.CONFIRMED).exists()
    start = ""
    if money:
        start = (
            "Začátek ani nemovitost už nejde změnit, "
            "ke smlouvě jsou vystavené předpisy nebo platby."
        )
    elif confirmed:
        start = "Začátek ani nemovitost už nejde změnit, smlouva má potvrzený dodatek."
    delete = ""
    received = Deposit.objects.filter(lease=lease, received_on__isnull=False).exists()
    if money or received:
        delete = (
            "Smlouvu s předpisy nebo platbami nelze smazat, patří k ní historie plateb. "
            "Pokud nájem skončil, nastavte konec smlouvy."
        )
    elif lease.documents.exists():
        delete = "Smlouvu s nahranými dokumenty nelze smazat. Nejdřív smažte dokumenty."
    elif confirmed:
        delete = "Smlouvu s potvrzeným dodatkem nelze smazat."
    return {"start": start, "delete": delete}


def change_term(
    lease, start: dt.date, end: dt.date | None, property_changed: bool, enforce: bool = True
) -> None:
    """Check a new start or end of the lease against its history and move the monthly items
    with it. Call inside a transaction with the lease row locked, before saving the lease.
    `enforce=False` (Administrace, #121) lets the start, property and end move past issued
    charges. Items starting after the new end still block it: they cannot end before they start."""
    from django.db.models import Max

    from ledger.models import Charge

    old_start, old_end = lease.start_date, lease.end_date
    if enforce and (start != old_start or property_changed):
        reason = lease_locks(lease)["start"]
        if reason:
            raise LeaseChangeError("start_date" if start != old_start else "property", reason)
    if end is not None and end != old_end:
        last = Charge.objects.filter(lease=lease).aggregate(last=Max("period"))["last"]
        if enforce and last and last > month_start(end):
            raise LeaseChangeError(
                "end_date",
                f"Předpisy jsou vystavené až za {last.month}/{last.year}, "
                f"konec smlouvy může být nejdříve {last.day}. {last.month}. {last.year}.",
            )
        if ChargeRule.objects.filter(lease=lease, valid_from__gt=end).exists():
            raise LeaseChangeError(
                "end_date", "Po tomto datu začínají položky z dodatku, konec dejte až po nich."
            )

    rules = ChargeRule.objects.filter(lease=lease)
    if start != old_start:
        rules.filter(valid_from=old_start).update(valid_from=start)
    if end != old_end:
        # Items that ran until the end of the lease follow it; none may outlast it.
        reaching = (
            rules.filter(valid_to__isnull=True)
            if old_end is None
            else rules.filter(valid_to=old_end)
        )
        reaching.update(valid_to=end)
        if end is not None:
            rules.filter(valid_to__gt=end).update(valid_to=end)
