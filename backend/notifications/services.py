"""Notifications (#44): optional e-mails to tenants and managers, and reminders to debtors.

Optional e-mails go out after the transaction commits, and a failed e-mail never undoes what
happened (a payment stays credited); the failure is in the organization's list of sent e-mails.
Reminders are proposed by a daily job and sent only after a manager approves them.
"""

import datetime as dt
import io
import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from mailing import Action, Email, app_url, b
from organizations.landlord import address_tenant
from organizations.models import Membership

from .models import Kind, Reminder

log = logging.getLogger(__name__)

TENANT_KINDS = {
    # kind: (organization switch, tenant switch, label for the portal)
    Kind.PAYMENT_RECEIVED: (
        "notify_tenant_payment_received",
        "notify_payment_received",
        "Platba přijata: potvrzení každé připsané platby",
    ),
}
MANAGER_KINDS = {
    Kind.BANK_REVIEW: "notify_bank_review",
    Kind.BANK_AUTO: "notify_bank_auto",
    Kind.TENANT_SIGNED: "notify_tenant_signed",
}
EXTRA_CHARGE_KINDS = ("one_off", "opening_balance")


class ReminderError(Exception):
    pass


def kc(halere: int) -> str:
    """28 000 Kč, 28 000,50 Kč."""
    whole, cents = divmod(abs(halere), 100)
    text = f"{whole:,}".replace(",", " ")
    if cents:
        text += f",{cents:02d}"
    return f"{'-' if halere < 0 else ''}{text} Kč"


def _date(value: dt.date) -> str:
    return f"{value.day}. {value.month}. {value.year}"


def portal_settings_url() -> str:
    """The tenant's settings page in the portal (#102)."""
    return app_url("/portal/nastaveni")


MANAGER_SETTINGS_URL = "/organizace/upozorneni"


def _after_commit(send, what: str) -> None:
    """Runs the e-mail once the transaction is committed; a failure is logged, not raised."""

    def run():
        try:
            send()
        except Exception:
            log.exception("Notification %s not sent", what)

    transaction.on_commit(run)


def tenant_wants(lease, kind: str) -> bool:
    org_flag, tenant_flag, _ = TENANT_KINDS[kind]
    tenant = lease.tenant
    return bool(
        tenant.email and getattr(lease.organization, org_flag) and getattr(tenant, tenant_flag)
    )


def _managers(organization, kind: str) -> list[str]:
    flag = MANAGER_KINDS[kind]
    rows = Membership.objects.filter(organization=organization, **{flag: True}).select_related(
        "user"
    )
    return sorted({m.user.email for m in rows if m.user.email and m.user.is_active})


def _send_to_managers(organization, kind: str, email: Email, lease=None) -> None:
    from mailing import send

    to = _managers(organization, kind)
    if not to:
        return
    email.settings_url = app_url(MANAGER_SETTINGS_URL)
    email.organization = organization.name
    # One e-mail per manager: nobody sees the others' addresses.
    for address in to:
        send(email, [address], organization=organization, kind=kind, lease=lease)


# Tenants ---------------------------------------------------------------------------------------


def payment_received(payment) -> None:
    """A payment was credited to the lease (bank or typed in)."""
    lease = payment.lease
    if lease is None or not tenant_wants(lease, Kind.PAYMENT_RECEIVED):
        return

    def send():
        from ledger import services as ledger
        from mailing import send as send_mail

        balance = ledger.lease_balance(lease)
        if balance["outstanding"]:
            state = f"Zbývá zaplatit {b(kc(balance['outstanding']))}."
        elif balance["credit"]:
            state = f"Nic nedlužíte, máte přeplatek {b(kc(balance['credit']))}."
        else:
            state = "Vše je zaplaceno, děkujeme."
        org = lease.organization
        send_mail(
            address_tenant(
                Email(
                    subject=f"Platba přijata: {kc(payment.amount)} · {lease.property.name}",
                    preheader=f"Přijali jsme vaši platbu {kc(payment.amount)}.",
                    paragraphs=[
                        f"přijali jsme vaši platbu {b(kc(payment.amount))} ze dne "
                        f"{_date(payment.received_on)} k nájmu {b(lease.property.name)}.",
                        state,
                    ],
                    action=Action("Otevřít portál nájemníka", app_url(f"/portal/{lease.pk}")),
                    organization=org.name,
                    settings_url=portal_settings_url(),
                ),
                org,
            ),
            [lease.tenant.email],
            organization=org,
            kind=Kind.PAYMENT_RECEIVED,
            lease=lease,
        )

    _after_commit(send, "payment_received")


def extra_charge(charge) -> None:
    """A one-off charge or the opening balance; the monthly charges are not announced."""
    lease = charge.lease
    # Money the tenant has to pay: always announced, nobody can switch it off (6. 12. 2026).
    if charge.kind not in EXTRA_CHARGE_KINDS or not lease.tenant.email:
        return

    def send():
        from mailing import send as send_mail

        org = lease.organization
        paragraphs = [
            f"k nájmu {b(lease.property.name)} je nový předpis {b(charge.label)} "
            f"na {b(kc(charge.amount))} se splatností {_date(charge.due_date)}.",
        ]
        if charge.note:
            paragraphs.append(charge.note)
        paragraphs.append(
            "Platební údaje a QR kód najdete v portálu nájemníka. Platí se na stejný účet "
            "a se stejným variabilním symbolem jako nájemné."
        )
        send_mail(
            address_tenant(
                Email(
                    subject=f"Nový předpis: {charge.label} · {lease.property.name}",
                    preheader=(
                        f"{charge.label}: {kc(charge.amount)}, splatnost {_date(charge.due_date)}."
                    ),
                    paragraphs=paragraphs,
                    action=Action("Otevřít portál nájemníka", app_url(f"/portal/{lease.pk}")),
                    organization=org.name,
                ),
                org,
            ),
            [lease.tenant.email],
            organization=org,
            kind=Kind.EXTRA_CHARGE,
            lease=lease,
        )

    _after_commit(send, "extra_charge")


def settlement(item) -> None:
    """Vyúčtování (#130): the file in the portal and the result; a nedoplatek with a QR code.

    Like a one-off charge, money matters are always announced; nobody can switch it off."""
    lease = item.lease
    if not lease.tenant.email:
        return

    def send():
        import segno

        from core.bank import BankAccountError, spayd
        from mailing import InlineImage
        from mailing import send as send_mail

        org = lease.organization
        place = lease.property.name
        paragraphs = [f"posíláme vyúčtování za {b(item.period)} k nájmu {b(place)}."]
        qr = None
        if item.result == "debt":
            charge = item.charge
            due = f" se splatností {b(_date(charge.due_date))}" if charge else ""
            paragraphs.append(f"Výsledkem je {b('nedoplatek ' + kc(item.amount))}{due}.")
            paragraphs.append(
                "Zaplaťte ho prosím zvlášť, mimo pravidelnou měsíční platbu: "
                f"účet {b(lease.bank_account)}, variabilní symbol {b(lease.variable_symbol)}, "
                f"částka {b(kc(item.amount))}. Nebo naskenujte QR kód v bankovní aplikaci."
            )
            try:
                code = spayd(
                    lease.bank_account,
                    item.amount,
                    lease.variable_symbol,
                    f"Nedoplatek vyuctovani {item.period}",
                    charge.due_date if charge else None,
                )
                png = io.BytesIO()
                segno.make(code, error="m").save(png, kind="png", scale=6, border=2)
                qr = InlineImage(png.getvalue(), f"QR platba: nedoplatek {kc(item.amount)}")
            except BankAccountError:
                paragraphs[-1] = (
                    f"Zaplaťte ho prosím zvlášť, mimo pravidelnou měsíční platbu, částku "
                    f"{b(kc(item.amount))}. Platební údaje najdete v portálu nájemníka."
                )
        elif item.result == "refund":
            account = lease.tenant.payment_account
            where = f"na váš účet {b(account)}" if account else "na váš účet"
            paragraphs.append(f"Výsledkem je {b('přeplatek ' + kc(item.amount))}.")
            paragraphs.append(f"Přeplatek vám pošleme zvlášť {where}. Pravidelné platby se nemění.")
        else:
            paragraphs.append("Zálohy pokryly náklady, nic nedoplácíte a nic se nevrací.")
        if item.note:
            paragraphs.append(item.note)
        result = item.get_result_display().lower()
        subject = f"Vyúčtování {item.period} · {place}: {result}"
        if item.amount:
            subject += f" {kc(item.amount)}"
        send_mail(
            address_tenant(
                Email(
                    subject=subject,
                    preheader=f"Vyúčtování {item.period}: {result}"
                    + (f" {kc(item.amount)}." if item.amount else "."),
                    paragraphs=paragraphs,
                    qr=qr,
                    action=Action("Otevřít vyúčtování v portálu", app_url(f"/portal/{lease.pk}")),
                    organization=org.name,
                ),
                org,
            ),
            [lease.tenant.email],
            organization=org,
            kind=Kind.SETTLEMENT,
            lease=lease,
        )

    _after_commit(send, "settlement")


# Managers --------------------------------------------------------------------------------------


def _amount(tx) -> str:
    return kc(tx.amount) if tx.currency == "CZK" else f"{tx.amount / 100:.2f} {tx.currency}"


def bank_review(tx) -> None:
    """A bank notice waits in Ke kontrole."""
    org = tx.organization

    def send():
        payer = tx.counter_name or tx.counter_account or "neznámý plátce"
        _send_to_managers(
            org,
            Kind.BANK_REVIEW,
            Email(
                subject=f"Platba ke kontrole: {_amount(tx)} · {payer}",
                preheader="Platbu z avíza je potřeba přiřadit ručně.",
                paragraphs=[
                    f"platba {b(_amount(tx))} ze dne {_date(tx.booked_on)} "
                    f"(plátce {b(payer)}) čeká na vaši kontrolu.",
                    tx.reason,
                ],
                action=Action("Otevřít Platby a banka", app_url("/platby")),
            ),
        )

    _after_commit(send, "bank_review")


def bank_auto(tx, lease) -> None:
    """A bank notice was credited by the rules (rent or the deposit)."""
    org = tx.organization

    def send():
        payer = tx.counter_name or tx.counter_account or "neznámý plátce"
        _send_to_managers(
            org,
            Kind.BANK_AUTO,
            Email(
                subject=f"Připsáno automaticky: {_amount(tx)} · {lease.property.name}",
                preheader=f"Platba {_amount(tx)} je připsaná ke smlouvě.",
                paragraphs=[
                    f"platba {b(_amount(tx))} ze dne {_date(tx.booked_on)} (plátce {b(payer)}) "
                    f"je připsaná ke smlouvě {b(lease.property.name)}.",
                    tx.reason,
                    "Pokud nesedí, zrušte přiřazení v Platby a banka.",
                ],
                action=Action("Otevřít Platby a banka", app_url("/platby")),
            ),
            lease=lease,
        )

    _after_commit(send, "bank_auto")


def tenant_signed(signer, declined: bool) -> None:
    """The tenant (or a co-tenant under their account) signed or declined a document."""
    request = signer.request
    document = request.document
    org = request.organization
    lease = document.lease

    def send():
        if declined:
            subject = f"Podpis odmítnut: {document.title}"
            lines = [
                f"{b(signer.name)} odmítl(a) podepsat dokument {b(document.title)} "
                f"k nájmu {b(lease.property.name)}.",
                f"Důvod: {signer.decline_reason}" if signer.decline_reason else "",
            ]
        else:
            subject = f"Podepsáno nájemníkem: {document.title}"
            lines = [
                f"{b(signer.name)} podepsal(a) dokument {b(document.title)} "
                f"k nájmu {b(lease.property.name)}.",
            ]
        _send_to_managers(
            org,
            Kind.TENANT_SIGNED,
            Email(
                subject=subject,
                preheader=_plain_first(lines),
                paragraphs=[line for line in lines if line],
                action=Action(
                    "Otevřít dokument", app_url(f"/smlouvy/{lease.pk}?dokument={document.pk}")
                ),
            ),
            lease=lease,
        )

    _after_commit(send, "tenant_signed")


def _plain_first(lines: list[str]) -> str:
    return lines[0].replace("\x02", "").replace("\x03", "")


# Reminders -------------------------------------------------------------------------------------


def _oldest_overdue(lease, today) -> dt.date | None:
    from ledger import services as ledger

    return min(
        (
            row["due_date"]
            for row in ledger.monthly_history(lease, today=today)
            if row["status"] in ("overdue", "partially_paid_overdue")
        ),
        default=None,
    )


def propose_reminders(organization, today: dt.date) -> int:
    """Proposes reminders for leases in debt past the organization's grace period. Idempotent."""
    from leasing.models import Lease
    from ledger import services as ledger

    if not organization.reminders_enabled:
        return 0
    leases = list(
        Lease.objects.filter(organization=organization)
        .exclude(status=Lease.Status.DRAFT)
        .select_related("tenant", "property")
    )
    balances = ledger.balances_by_lease([lease.pk for lease in leases], today)
    created = 0
    for lease in leases:
        overdue = balances[lease.pk]["overdue"]
        if not overdue or not lease.tenant.email:
            continue
        oldest = _oldest_overdue(lease, today)
        if oldest is None or (today - oldest).days < organization.reminder_after_days:
            continue
        last = (
            Reminder.objects.filter(lease=lease, status=Reminder.Status.SENT)
            .order_by("-sent_at")
            .first()
        )
        if last and (today - timezone.localdate(last.sent_at)).days < (
            organization.reminder_repeat_days
        ):
            continue
        try:
            with transaction.atomic():
                Reminder.objects.create(
                    organization=organization,
                    lease=lease,
                    status=Reminder.Status.PROPOSED,
                    overdue=overdue,
                    oldest_due=oldest,
                    proposed_on=today,
                )
            created += 1
        except IntegrityError:  # An open reminder exists (or was created concurrently).
            continue
    return created


def run_reminders(organization, today: dt.date) -> dict:
    """Reminders switched on: propose for the debtors and send right away (#44, no approval).

    A reminder held back (a payment for the lease waits in the bank queue) stays waiting with
    the reason and is tried again on the next run. Failed or unclear ones wait for a manager.
    """
    created = propose_reminders(organization, today)
    sent = held = 0
    waiting = Reminder.objects.filter(
        organization=organization, status=Reminder.Status.PROPOSED
    ).values_list("pk", flat=True)
    for pk in list(waiting):
        try:
            reminder = send_reminder(Reminder(pk=pk), None)
        except ReminderError as exc:
            Reminder.objects.filter(pk=pk, status=Reminder.Status.PROPOSED).update(
                note=str(exc)[:300]
            )
            held += 1
            continue
        sent += reminder.status == Reminder.Status.SENT
    return {"created": created, "sent": sent, "held": held}


def run_all(today: dt.date) -> int:
    from organizations.models import Organization

    return sum(
        run_reminders(org, today)["sent"]
        for org in Organization.objects.filter(reminders_enabled=True, suspended_at__isnull=True)
    )


def _pending_bank_payment(lease) -> bool:
    from banking.models import BankTransaction
    from banking.services import OPEN

    return BankTransaction.objects.filter(
        organization_id=lease.organization_id, suggested_lease=lease, status__in=OPEN
    ).exists()


def send_reminder(reminder: Reminder, user) -> Reminder:
    """Re-check the debt, then send (the daily run, or a manager resending a failed one).

    Never sent twice by itself: `user` is None for the automatic run.
    """
    from ledger import services as ledger
    from mailing import send as send_mail

    with transaction.atomic():
        reminder = (
            Reminder.objects.select_for_update()
            .select_related("lease__tenant", "lease__property", "organization")
            .get(pk=reminder.pk)
        )
        if reminder.status not in (Reminder.Status.PROPOSED, Reminder.Status.FAILED):
            raise ReminderError("Upomínka už je vyřízená.")
        lease = reminder.lease
        today = timezone.localdate()
        balance = ledger.lease_balance(lease, today=today)
        reminder.decided_at, reminder.decided_by = timezone.now(), user
        if not balance["overdue"]:
            reminder.status = Reminder.Status.PAID
            reminder.note = "Nájemník mezitím zaplatil, upomínka se neodeslala."
            reminder.save(update_fields=["status", "note", "decided_at", "decided_by"])
            return reminder
        if _pending_bank_payment(lease):
            raise ReminderError(
                "Ve frontě Platby a banka čeká platba navržená k této smlouvě. "
                "Upomínka počká, dokud ji nevyřídíte."
            )
        if not lease.tenant.email:
            raise ReminderError("Nájemník nemá e-mail.")
        reminder.overdue = balance["overdue"]
        reminder.oldest_due = _oldest_overdue(lease, today) or reminder.oldest_due
        reminder.status = Reminder.Status.SENDING
        reminder.note = ""
        reminder.save(
            update_fields=["status", "overdue", "oldest_due", "note", "decided_at", "decided_by"]
        )
    # Committed as "sending" first: if the process dies while sending, the manager sees an
    # unclear outcome and checks it, instead of the tenant getting the reminder twice.
    org = reminder.organization
    payment = []
    if lease.bank_account:
        payment.append(f"Účet: {b(lease.bank_account)}")
    if lease.variable_symbol:
        payment.append(f"Variabilní symbol: {b(lease.variable_symbol)}")
    try:
        send_mail(
            address_tenant(
                Email(
                    subject=f"Upomínka: nájemné po splatnosti · {lease.property.name}",
                    preheader=f"Po splatnosti je {kc(reminder.overdue)}.",
                    paragraphs=[
                        f"k nájmu {b(lease.property.name)} evidujeme po splatnosti "
                        f"{b(kc(reminder.overdue))}, nejstarší částka byla splatná "
                        f"{_date(reminder.oldest_due)}.",
                        "Prosíme o úhradu. Pokud jste už zaplatili, tento e-mail ignorujte, "
                        "platba se brzy objeví v portálu.",
                        *payment,
                    ],
                    action=Action("Zaplatit přes portál", app_url(f"/portal/{lease.pk}")),
                    organization=org.name,
                ),
                org,
            ),
            [lease.tenant.email],
            organization=org,
            kind=Kind.REMINDER,
            lease=lease,
        )
    except Exception as exc:
        Reminder.objects.filter(pk=reminder.pk).update(
            status=Reminder.Status.FAILED, note=f"Odeslání selhalo: {exc}"[:300]
        )
        reminder.refresh_from_db()
        return reminder
    Reminder.objects.filter(pk=reminder.pk).update(
        status=Reminder.Status.SENT, sent_at=timezone.now()
    )
    reminder.refresh_from_db()
    return reminder


@transaction.atomic
def dismiss_reminder(reminder: Reminder, user) -> Reminder:
    reminder = Reminder.objects.select_for_update().get(pk=reminder.pk)
    if reminder.status not in (
        Reminder.Status.PROPOSED,
        Reminder.Status.FAILED,
        Reminder.Status.SENDING,
    ):
        raise ReminderError("Upomínka už je vyřízená.")
    reminder.status = Reminder.Status.DISMISSED
    reminder.decided_at, reminder.decided_by = timezone.now(), user
    reminder.save(update_fields=["status", "decided_at", "decided_by"])
    return reminder


@transaction.atomic
def mark_sent(reminder: Reminder, user) -> Reminder:
    """The manager checked an unclear outcome: the reminder did reach the tenant."""
    reminder = Reminder.objects.select_for_update().get(pk=reminder.pk)
    if reminder.status != Reminder.Status.SENDING:
        raise ReminderError("Jako odeslanou jde označit jen upomínku s nejasným výsledkem.")
    reminder.status = Reminder.Status.SENT
    reminder.sent_at = timezone.now()
    reminder.decided_at, reminder.decided_by = timezone.now(), user
    reminder.note = "Odeslání ověřil správce."
    reminder.save(update_fields=["status", "sent_at", "decided_at", "decided_by", "note"])
    return reminder
