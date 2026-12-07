"""Bank notices -> BankTransaction -> Payment.

A clear incoming payment is credited automatically (#77): by its VS, or without a VS by the payer's
known account. Everything else waits for the manager in the queue, with the reason.
"""

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from leasing.models import Lease, Tenant
from ledger import services as ledger
from ledger.models import Deposit, Payment
from notifications import services as notify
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


def _tenants_paying_from(organization, counter_account: str) -> set:
    """Tenants who pay from this account: typed in at the tenant, or seen on a payment before."""
    if not counter_account:
        return set()
    wanted = accounts.normalize(counter_account)
    tenants = {
        pk
        for pk, acc in Tenant.objects.filter(organization=organization)
        .exclude(payment_account="")
        .values_list("pk", "payment_account")
        if accounts.normalize(acc) == wanted
    }
    rows = Payment.objects.filter(
        organization=organization, lease__isnull=False, cancelled_at__isnull=True
    ).exclude(counter_account="")
    tenants |= {
        tenant
        for tenant, acc in rows.values_list("lease__tenant_id", "counter_account")
        if accounts.normalize(acc) == wanted
    }
    return tenants


def _debt(lease: Lease, today) -> tuple[int, object]:
    """What the lease owes today and the due date of its oldest unpaid month (or None)."""
    balance = ledger.lease_balance(lease, as_of=today, today=today)
    unpaid = [row["due_date"] for row in balance["history"] if row["remaining"]]
    return balance["outstanding"], min(unpaid, default=None)


def _pick_by_debt(leases: list[Lease], amount: int, today) -> tuple[Lease | None, str]:
    """Among one payer's leases: the one owing exactly the amount, else the oldest debt."""
    deposits = [x for x in leases if _pending_deposit(x, amount)]
    if len(deposits) == 1:
        return deposits[0], "čeká na jistotu v této výši"
    debts = {lease.pk: _debt(lease, today) for lease in leases}
    exact = [x for x in leases if debts[x.pk][0] == amount]
    if len(exact) == 1:
        return exact[0], "částka přesně odpovídá dluhu"
    owing = [x for x in leases if debts[x.pk][1] is not None]
    if not owing:
        return None, ""
    oldest = min(debts[x.pk][1] for x in owing)
    first = [x for x in owing if debts[x.pk][1] == oldest]
    if len(first) == 1:
        return first[0], "má nejstarší nezaplacený předpis"
    return None, ""


OUTGOING_REASON = "Odchozí platba, s nájmem nesouvisí."
DEPOSIT_NOTE = " Částka odpovídá nezaplacené jistotě, zapsáno jako její přijetí."


def _pending_deposit(lease: Lease, amount: int) -> Deposit | None:
    """The lease's unpaid deposit when the payment is exactly its amount (#42)."""
    return Deposit.objects.filter(lease=lease, received_on__isnull=True, amount=amount).first()


def decide(
    organization, notice: airbank.Notice, verified: bool, today=None
) -> tuple[str, Lease | None, str, Deposit | None]:
    """Status (MATCHED = credit automatically, or REVIEW), the lease, the reason shown and the
    deposit when the payment is the lease's deposit rather than rent."""
    status, lease, reason = _decide_lease(organization, notice, verified, today)
    deposit = None
    if status == BankTransaction.Status.MATCHED:
        deposit = _pending_deposit(lease, notice.amount)
        if deposit:
            reason += DEPOSIT_NOTE
    return status, lease, reason, deposit


def _decide_lease(
    organization, notice: airbank.Notice, verified: bool, today=None
) -> tuple[str, Lease | None, str]:
    review = BankTransaction.Status.REVIEW
    matched = BankTransaction.Status.MATCHED
    today = today or timezone.localdate()
    if notice.direction == "out":  # Never rent (#135): no queue, no e-mail, even unverified.
        return BankTransaction.Status.IGNORED, None, OUTGOING_REASON
    if not verified:
        return review, None, "Avízo nemá platný podpis banky. Ověřte platbu v bankovnictví."
    if notice.currency != "CZK":
        return review, None, f"Platba v měně {notice.currency}, přiřaďte ji ručně."
    own = accounts.normalize(notice.own_account)
    if own not in receiving_accounts(organization):
        return review, None, f"Platba přišla na účet {own}, který není u žádné smlouvy."
    leases = [
        lease
        for lease in Lease.objects.filter(organization=organization)
        .exclude(status=Lease.Status.DRAFT)
        .select_related("property", "tenant")
        if accounts.normalize(lease.bank_account) == own
    ]
    payers = _tenants_paying_from(organization, notice.counter_account)
    known = [x for x in leases if x.tenant_id in payers]
    vs = notice.variable_symbol
    if vs:
        hits = [x for x in leases if x.variable_symbol and _vs(x.variable_symbol) == _vs(vs)]
        if len(hits) > 1:
            return review, None, f"VS {vs} má více smluv, vyberte správnou."
        if hits:
            lease = hits[0]
            reason = f"Připsáno podle VS {vs} ke smlouvě {lease_label(lease)}."
            others = [x for x in known if x.tenant_id != lease.tenant_id]
            if others:
                reason += f" Z tohoto účtu se dřív platilo za {lease_label(others[0])}."
            return matched, lease, reason
        prefix = f"VS {vs} nepatří žádné smlouvě"
    else:
        prefix = "Platba bez VS"
    if not known:
        return review, None, f"{prefix} a účet plátce neznáme, vyberte smlouvu."
    if len(known) == 1:
        lease = known[0]
        return (
            matched,
            lease,
            f"{prefix}, připsáno podle účtu plátce ke smlouvě {lease_label(lease)}.",
        )
    lease, why = _pick_by_debt(known, notice.amount, today)
    if lease is None:
        return (
            review,
            None,
            f"{prefix}, účet plátce má více smluv a podle dluhu nejde vybrat. Vyberte smlouvu.",
        )
    return (
        matched,
        lease,
        f"{prefix}, účet plátce má více smluv. Připsáno ke smlouvě {lease_label(lease)}, "
        f"která {why}.",
    )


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
    if organization.suspended_at is not None:
        raise BankError("Organizace je pozastavená, avízo je odmítnuté.")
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
    status, lease, reason, deposit = decide(organization, notice, bool(verified_banks))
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
                status=BankTransaction.Status.REVIEW,
                suggested_lease=lease,
                reason=reason[:300],
            )
            if status == BankTransaction.Status.IGNORED:
                tx.status, tx.decided_at = status, timezone.now()
                tx.save(update_fields=["status", "decided_at"])
            if deposit is not None:
                try:
                    with transaction.atomic():
                        _record_deposit(tx, deposit, None, auto=True)
                except BankError:  # Received meanwhile by another notice: this one is rent.
                    deposit = None
                    tx.reason = reason.removesuffix(DEPOSIT_NOTE)[:300]
                    tx.save(update_fields=["reason"])
            if deposit is None and status == BankTransaction.Status.MATCHED:
                _record(tx, lease, None, auto=True)
            elif status == BankTransaction.Status.REVIEW:
                notify.bank_review(tx)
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
    return _record(tx, lease, user)


def _record(tx: BankTransaction, lease: Lease, user, auto=False) -> BankTransaction:
    """The Payment for the transaction. Runs in the caller's transaction."""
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
    tx.auto = auto
    tx.decided_at, tx.decided_by = timezone.now(), user
    tx.save(update_fields=["payment", "status", "auto", "decided_at", "decided_by"])
    notify.payment_received(tx.payment)
    if auto:
        notify.bank_auto(tx, lease)
    return tx


def _record_deposit(tx: BankTransaction, deposit: Deposit, user, auto=False) -> BankTransaction:
    """The deposit is received on the bank's booking date. Runs in the caller's transaction."""
    deposit = Deposit.objects.select_for_update().get(pk=deposit.pk)
    if deposit.received_on:
        raise BankError("Jistota této smlouvy už je přijatá.")
    if deposit.amount != tx.amount:
        raise BankError(
            "Částka platby se liší od výše jistoty. Upravte jistotu u smlouvy, "
            "nebo platbu zapište jako nájemné."
        )
    deposit.received_on = tx.booked_on
    deposit.save(update_fields=["received_on"])
    tx.deposit = deposit
    tx.status = BankTransaction.Status.MATCHED
    tx.auto = auto
    tx.decided_at, tx.decided_by = timezone.now(), user
    tx.save(update_fields=["deposit", "status", "auto", "decided_at", "decided_by"])
    if auto:
        notify.bank_auto(tx, deposit.lease)
    return tx


@transaction.atomic
def confirm_deposit(tx: BankTransaction, lease: Lease, user) -> BankTransaction:
    """The manager records an incoming payment as the lease's deposit received."""
    tx = BankTransaction.objects.select_for_update().get(pk=tx.pk)
    if tx.status not in OPEN:
        raise BankError("Platba už je vyřízená.")
    if tx.direction != BankTransaction.Direction.IN or tx.currency != "CZK":
        raise BankError("Jako jistotu jde zapsat jen příchozí platbu v korunách.")
    if lease.organization_id != tx.organization_id:
        raise BankError("Smlouva patří jiné organizaci.")
    deposit = Deposit.objects.filter(lease=lease).first()
    if deposit is None:
        raise BankError("Smlouva nemá jistotu. Nejdřív ji zadejte u smlouvy.")
    return _record_deposit(tx, deposit, user)


@transaction.atomic
def unmatch(tx: BankTransaction, user) -> BankTransaction:
    """Cancels the payment and returns the transaction to the queue (to credit it elsewhere)."""
    tx = BankTransaction.objects.select_for_update().get(pk=tx.pk)
    if tx.status != BankTransaction.Status.MATCHED:
        raise BankError("Zrušit jde jen přiřazení zapsané platby.")
    if tx.deposit_id:
        deposit = Deposit.objects.select_for_update().get(pk=tx.deposit_id)
        if deposit.returned_on:
            raise BankError("Jistota už je vrácená, přijetí nejde zrušit.")
        deposit.received_on = None
        deposit.save(update_fields=["received_on"])
        label = lease_label(deposit.lease)
        tx.deposit = None
        tx.status = BankTransaction.Status.REVIEW
        tx.auto = False
        tx.suggested_lease = None
        tx.decided_at, tx.decided_by = None, None
        tx.reason = (
            f"Přijetí jistoty ke smlouvě {label} je zrušené. Vyberte smlouvu, "
            "nebo platbu označte jako nesouvisející."
        )[:300]
        tx.save(
            update_fields=[
                "deposit",
                "status",
                "auto",
                "suggested_lease",
                "decided_at",
                "decided_by",
                "reason",
            ]
        )
        return tx
    label = lease_label(tx.payment.lease)
    ledger.cancel_payment(tx.payment, "Přiřazení zrušeno v Platby a banka.", user)
    tx.refresh_from_db()
    tx.reason = (
        f"Přiřazení ke smlouvě {label} je zrušené. Vyberte jinou smlouvu, "
        "nebo platbu označte jako nesouvisející."
    )[:300]
    tx.save(update_fields=["reason"])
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
def ignore_all(organization, ids, user) -> int:
    """ "Označit vše jako nesouvisející" (#135): the listed payments still open in the queue.
    One handled meanwhile by someone else is skipped."""
    return BankTransaction.objects.filter(
        organization=organization, pk__in=ids, status__in=OPEN
    ).update(status=BankTransaction.Status.IGNORED, decided_at=timezone.now(), decided_by=user)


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


RAW_LIMIT = 1_000_000  # characters of the original message kept for a rejected notice


def record_rejected(raw: bytes, source: str, reason: str):
    """Stores a refused notice once for Administrace (#94); repeated loads only touch it."""
    import hashlib

    from .models import RejectedNotice

    digest = hashlib.sha256(raw).hexdigest()
    subject = sender = ""
    organization = None
    try:
        message = mail.read(raw, lambda *a, **k: None)
        subject = message.subject
        sender = message.sender_domain
        organization = Organization.objects.filter(
            inbound_token__in=mail.inbound_tokens(message)
        ).first()
    except Exception:  # noqa: BLE001 - an unreadable message is still worth keeping
        pass
    notice, created = RejectedNotice.objects.get_or_create(
        digest=digest,
        defaults={
            "source": source,
            "reason": reason[:300],
            "subject": subject[:300],
            "sender": sender[:300],
            "organization": organization,
            "raw": raw.decode("utf-8", errors="replace")[:RAW_LIMIT],
        },
    )
    if not created:
        notice.reason = reason[:300]
        notice.save(update_fields=["reason", "last_seen_at"])
    return notice


def reprocess(notice, actor=None, request=None):
    """Zpracovat znovu (#94): the normal ingest again; deduplicated, so safe to repeat.

    Returns (notice, transaction or None). A failure keeps the notice with the new reason."""
    from django.utils import timezone

    from administration.models import AuditEntry, record

    try:
        tx, created = ingest(notice.raw.encode("utf-8"))
    except BankError as exc:
        notice.reason = str(exc)[:300]
        notice.save(update_fields=["reason", "last_seen_at"])
        record(
            AuditEntry.Action.REPROCESS_NOTICE,
            actor=actor,
            organization=notice.organization,
            detail=f"Znovu odmítnuto: {exc}",
            request=request,
        )
        return notice, None
    notice.resolved_at = timezone.now()
    notice.transaction = tx
    notice.organization = tx.organization
    notice.save(update_fields=["resolved_at", "transaction", "organization", "last_seen_at"])
    record(
        AuditEntry.Action.REPROCESS_NOTICE,
        actor=actor,
        organization=tx.organization,
        detail=("Zpracováno" if created else "Už načtené dříve")
        + f": {tx.amount / 100:.2f} {tx.currency}, {tx.get_status_display()}",
        request=request,
    )
    return notice, tx
