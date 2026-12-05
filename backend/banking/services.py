"""Bank notices -> BankTransaction -> (after the manager confirms) Payment.

For now every match is only proposed: the manager confirms each payment, so the rules can be
checked for a cycle before anything is recorded automatically (requirements, Bankovní import).
"""

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from leasing.models import Lease
from ledger.models import Payment
from organizations.models import Organization

from . import accounts, airbank, mail
from .models import BankTransaction

# Signing domain -> parser. A notice from another bank is rejected with a clear message.
PARSERS = {airbank.DOMAIN: airbank}
BANK_NAMES = {airbank.DOMAIN: "Air Bank"}


class BankError(Exception):
    pass


def _vs(value: str) -> str:
    return value.lstrip("0")


def lease_label(lease: Lease) -> str:
    return f"{lease.property.name} ({lease.tenant_names})"


def receiving_accounts(organization) -> set[str]:
    values = Lease.objects.filter(organization=organization).values_list("bank_account", flat=True)
    return {accounts.normalize(v) for v in values if v}


def _leases_paid_from(organization, counter_account: str) -> set[int]:
    """Leases this payer's account paid before (confirmed by a manager or typed in)."""
    if not counter_account:
        return set()
    wanted = accounts.normalize(counter_account)
    rows = Payment.objects.filter(
        organization=organization, lease__isnull=False, cancelled_at__isnull=True
    ).exclude(counter_account="")
    return {
        lease
        for lease, acc in rows.values_list("lease_id", "counter_account")
        if accounts.normalize(acc) == wanted
    }


def decide(organization, notice: airbank.Notice, verified: bool) -> tuple[str, Lease | None, str]:
    """Status, proposed lease and the reason the manager sees."""
    review = BankTransaction.Status.REVIEW
    if not verified:
        return review, None, "Avízo nemá platný podpis banky. Ověřte platbu v bankovnictví."
    if notice.direction == "out":
        return review, None, "Odchozí platba. Pokud se týká nájmu, zaznamenejte ji ručně."
    if notice.currency != "CZK":
        return review, None, f"Platba v měně {notice.currency}, přiřaďte ji ručně."
    own = accounts.normalize(notice.own_account)
    if own not in receiving_accounts(organization):
        return review, None, f"Platba přišla na účet {own}, který není u žádné smlouvy."
    leases = [
        lease
        for lease in Lease.objects.filter(organization=organization)
        .exclude(status=Lease.Status.DRAFT)
        .select_related("property")
        .prefetch_related("tenants")
        if accounts.normalize(lease.bank_account) == own
    ]
    paid_before = _leases_paid_from(organization, notice.counter_account)
    if notice.variable_symbol:
        hits = [
            x
            for x in leases
            if x.variable_symbol and _vs(x.variable_symbol) == _vs(notice.variable_symbol)
        ]
        if len(hits) > 1:
            return review, None, f"VS {notice.variable_symbol} má více smluv, vyberte správnou."
        if not hits:
            return review, None, f"VS {notice.variable_symbol} nepatří žádné smlouvě, vyberte ji."
        lease = hits[0]
        if paid_before and lease.pk not in paid_before:
            return (
                review,
                lease,
                (
                    f"VS ukazuje na {lease_label(lease)}, ale z tohoto účtu se dřív platilo "
                    "za jinou smlouvu. Ověřte, ke které platba patří."
                ),
            )
        return (
            BankTransaction.Status.PROPOSED,
            lease,
            (f"VS {notice.variable_symbol} patří ke smlouvě {lease_label(lease)}."),
        )
    known = [x for x in leases if x.pk in paid_before]
    if len(known) == 1:
        return (
            BankTransaction.Status.PROPOSED,
            known[0],
            (f"Bez VS, ale z tohoto účtu se dřív platilo za {lease_label(known[0])}."),
        )
    return review, None, "Platba bez VS z neznámého účtu, vyberte smlouvu."


def ingest(
    raw: bytes, organization: Organization | None = None, *, source=None, dnsfunc=None
) -> tuple[BankTransaction, bool]:
    """Stores a notice once (by Message-ID or the bank's transaction code). Safe to repeat."""
    message = mail.read(raw, dnsfunc)
    if organization is None:
        organization = Organization.objects.filter(
            inbound_token__in=mail.inbound_tokens(message)
        ).first()
        if organization is None:
            raise BankError("Avízo nebylo posláno na adresu žádné organizace.")
    verified_banks = [d for d in message.signed_by if d in PARSERS]
    domain = verified_banks[0] if verified_banks else message.sender_domain
    parser = PARSERS.get(domain)
    if parser is None:
        raise BankError("Tento e-mail není avízo podporované banky (zatím umíme Air Bank).")
    try:
        notice = parser.parse(message.subject, message.text)
    except parser.NotRecognized as exc:
        raise BankError(f"Avízo se nepodařilo přečíst: {exc}") from exc

    same = BankTransaction.objects.filter(organization=organization).filter(
        Q(source_key=message.source_key)
        | (Q(bank=domain, bank_reference=notice.bank_reference) & ~Q(bank_reference=""))
    )
    existing = same.first()
    if existing:
        return existing, False
    status, lease, reason = decide(organization, notice, bool(verified_banks))
    try:
        with transaction.atomic():
            tx = BankTransaction.objects.create(
                organization=organization,
                source=source or BankTransaction.Source.EMAIL,
                source_key=message.source_key,
                bank=domain,
                verified=bool(verified_banks),
                direction=notice.direction,
                amount=notice.amount,
                currency=notice.currency,
                booked_on=notice.booked_on,
                own_account=accounts.normalize(notice.own_account),
                counter_account=accounts.normalize(notice.counter_account),
                counter_name=notice.counter_name[:200],
                variable_symbol=notice.variable_symbol,
                bank_reference=notice.bank_reference,
                subject=message.subject[:300],
                raw=raw.decode("utf-8", errors="replace"),
                status=status,
                suggested_lease=lease,
                reason=reason[:300],
            )
    except IntegrityError:  # The same notice stored concurrently.
        return same.first(), False
    return tx, True


OPEN = (BankTransaction.Status.PROPOSED, BankTransaction.Status.REVIEW)


@transaction.atomic
def confirm(tx: BankTransaction, lease: Lease, user) -> BankTransaction:
    tx = BankTransaction.objects.select_for_update().get(pk=tx.pk)
    if tx.status not in OPEN:
        raise BankError("Platba už je vyřízená.")
    if tx.direction != BankTransaction.Direction.IN:
        raise BankError("Ke smlouvě jde přiřadit jen příchozí platbu.")
    if tx.currency != "CZK":
        raise BankError("Platbu v cizí měně zaznamenejte ručně v korunách.")
    if lease.organization_id != tx.organization_id:
        raise BankError("Smlouva patří jiné organizaci.")
    note = " · ".join(
        filter(
            None,
            [
                BANK_NAMES.get(tx.bank, tx.bank),
                tx.counter_name,
                tx.bank_reference and f"kód {tx.bank_reference}",
            ],
        )
    )
    tx.payment = Payment.objects.create(
        organization_id=tx.organization_id,
        lease=lease,
        source=Payment.Source.BANK,
        received_on=tx.booked_on,
        amount=tx.amount,
        variable_symbol=tx.variable_symbol,
        counter_account=tx.counter_account,
        note=note,
        recorded_by=user,
    )
    tx.status = BankTransaction.Status.MATCHED
    tx.decided_at, tx.decided_by = timezone.now(), user
    tx.save(update_fields=["payment", "status", "decided_at", "decided_by"])
    return tx


@transaction.atomic
def ignore(tx: BankTransaction, user) -> BankTransaction:
    tx = BankTransaction.objects.select_for_update().get(pk=tx.pk)
    if tx.status not in OPEN:
        raise BankError("Platba už je vyřízená.")
    tx.status = BankTransaction.Status.IGNORED
    tx.decided_at, tx.decided_by = timezone.now(), user
    tx.save(update_fields=["status", "decided_at", "decided_by"])
    return tx


@transaction.atomic
def reopen(tx: BankTransaction, user) -> BankTransaction:
    """Undo "Nesouvisí s nájmem". A matched payment is undone by cancelling the Payment."""
    tx = BankTransaction.objects.select_for_update().get(pk=tx.pk)
    if tx.status != BankTransaction.Status.IGNORED:
        raise BankError("Vrátit ke kontrole jde jen platbu označenou jako nesouvisející.")
    tx.status = BankTransaction.Status.REVIEW
    tx.decided_at, tx.decided_by = None, None
    tx.save(update_fields=["status", "decided_at", "decided_by"])
    return tx
