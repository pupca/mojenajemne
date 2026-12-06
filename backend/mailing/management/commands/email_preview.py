"""Writes every e-mail of the app, filled with made-up data, as HTML and text files to look at.

    uv run python manage.py email_preview [--out DIR]

The data are created in a transaction that is rolled back, and nothing is sent.
"""

import base64
import datetime as dt
from email.mime.base import MIMEBase
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management.base import BaseCommand
from django.db import transaction
from django.test.utils import override_settings
from django.utils.html import escape

from banking.models import BankTransaction
from leasing.models import Lease, LeaseDocument, Property, Tenant
from ledger.models import Charge, Payment, Settlement
from notifications import services as notify
from notifications.models import Reminder
from organizations import members
from organizations.models import Membership, Organization
from portal import invites
from signing import services
from signing.models import SignatureRequest, Signer


class _Rollback(Exception):
    pass


def _send_all() -> list[tuple[str, object]]:
    User = get_user_model()
    org = Organization.objects.create(name="Správa Pod Dvorem")
    owner = User.objects.create_user(
        "petra@example.test", "petra@example.test", first_name="Petra", last_name="Správcová"
    )
    Membership.objects.create(user=owner, organization=org, role=Membership.Role.OWNER)
    flat = Property.objects.create(organization=org, name="Byt 2B", address="Pod Dvorem 12")
    tenant = Tenant.objects.create(
        organization=org, name="Jana Nováková", email="jana@example.test"
    )
    lease = Lease.objects.create(
        organization=org,
        property=flat,
        tenant=tenant,
        start_date=dt.date(2026, 6, 1),
        variable_symbol="2026002",
    )
    document = LeaseDocument(organization=org, lease=lease, title="Dodatek č. 1 – nové nájemné")

    sent = []

    def capture(name, send):
        send()
        sent.append((name, mail.outbox[-1]))

    eva = User.objects.create_user("eva@example.test", "eva@example.test")
    eva.set_unusable_password()
    eva.save()
    membership = Membership.objects.create(user=eva, organization=org)
    capture("Pozvánka do organizace", lambda: members.send_invitation(membership, owner))
    capture("Dokument k podpisu (nový nájemník)", lambda: invites.invite(tenant, document))
    tenant.user.set_password("synteticke-heslo-2026")
    tenant.user.save()
    capture("Pozvánka do portálu (má účet)", lambda: invites.invite(tenant))
    signer = Signer(
        request=SignatureRequest(organization=org, document=document),
        tenant=tenant,
        email=tenant.email,
    )
    capture("Dokument k podpisu (má účet)", lambda: services._notify_tenant(signer))
    capture("Nové heslo", lambda: invites.send_password_reset(tenant.email))
    capture(
        "Podepsaný dokument",
        lambda: services._send_signed(
            document.title, b"%PDF-1.4 synthetic", [tenant.email, owner.email], org, lease
        ),
    )

    # Notifications (#44): sent right away here instead of after the commit.
    lease.status = Lease.Status.ACTIVE
    lease.bank_account = "19-2000145399/0800"
    lease.save()
    Charge.objects.create(
        organization=org,
        lease=lease,
        kind=Charge.Kind.RENT,
        label="Nájemné",
        period=dt.date(2026, 11, 1),
        due_date=dt.date(2026, 10, 15),
        amount=28_000_00,
    )
    payment = Payment.objects.create(
        organization=org, lease=lease, received_on=dt.date(2026, 10, 14), amount=20_000_00
    )
    one_off = Charge(
        organization=org,
        lease=lease,
        kind=Charge.Kind.ONE_OFF,
        label="Výměna zámku",
        due_date=dt.date(2026, 12, 20),
        amount=1_500_00,
        note="Ztracené klíče, výměna vložky 2. 12. 2026.",
    )
    tx = BankTransaction(
        organization=org,
        amount=28_000_00,
        booked_on=dt.date(2026, 12, 5),
        counter_name="Jana Nováková",
        variable_symbol="777",
        reason="VS 777 nepatří žádné smlouvě a účet plátce neznáme, vyberte smlouvu.",
    )
    Membership.objects.filter(organization=org).update(notify_bank_auto=True)
    with patch.object(notify, "_after_commit", lambda send, what: send()):
        capture("Platba přijata", lambda: notify.payment_received(payment))
        capture("Mimořádný předpis", lambda: notify.extra_charge(one_off))
        debt = Charge(lease=lease, due_date=dt.date(2027, 1, 31), amount=1_200_00)
        capture(
            "Vyúčtování s nedoplatkem",
            lambda: notify.settlement(
                Settlement(lease=lease, period="2026", result="debt", amount=1_200_00, charge=debt)
            ),
        )
        capture(
            "Vyúčtování s přeplatkem",
            lambda: notify.settlement(
                Settlement(lease=lease, period="2026", result="refund", amount=3_000_00)
            ),
        )
        capture("Platba ke kontrole (správci)", lambda: notify.bank_review(tx))
        tx.reason = "Připsáno podle VS 2026002 ke smlouvě Byt 2B (Jana Nováková)."
        capture("Připsáno automaticky (správci)", lambda: notify.bank_auto(tx, lease))
        signed = Signer(
            request=SignatureRequest(organization=org, document=document),
            tenant=tenant,
            name=tenant.name,
            decline_reason="Nesouhlasím s výší nájemného.",
        )
        capture("Nájemník odmítl podpis (správci)", lambda: notify.tenant_signed(signed, True))
    reminder = Reminder.objects.create(
        organization=org,
        lease=lease,
        status=Reminder.Status.PROPOSED,
        overdue=8_000_00,
        oldest_due=dt.date(2026, 10, 15),
        proposed_on=dt.date(2026, 12, 6),
    )
    capture("Upomínka", lambda: notify.send_reminder(reminder, owner))
    return sent


class Command(BaseCommand):
    help = "Writes every e-mail with made-up data as HTML and text files (nothing is sent)."

    def add_arguments(self, parser):
        parser.add_argument("--out", default="email-preview", help="directory for the files")

    def handle(self, *args, out, **options):
        sent = []
        mail.outbox = []
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            try:
                with transaction.atomic():
                    sent = _send_all()
                    raise _Rollback
            except _Rollback:
                pass
        directory = Path(out)
        directory.mkdir(parents=True, exist_ok=True)
        links = []
        for number, (name, message) in enumerate(sent, 1):
            stem = f"{number:02d}"
            html = message.alternatives[0][0]
            files = []
            for attachment in message.attachments:
                if isinstance(attachment, MIMEBase):  # An inline image (QR Platba): shown in place.
                    cid = attachment["Content-ID"].strip("<>")
                    data = base64.b64encode(attachment.get_payload(decode=True)).decode()
                    html = html.replace(f"cid:{cid}", f"data:image/png;base64,{data}")
                else:
                    files.append(attachment[0])
            (directory / f"{stem}.html").write_text(html)
            (directory / f"{stem}.txt").write_text(
                f"Předmět: {message.subject}\nKomu: {', '.join(message.to)}\n"
                f"Přílohy: {', '.join(files) or '-'}\n\n{message.body}"
            )
            links.append(
                f'<li><a href="{stem}.html">{escape(name)}</a> · <a href="{stem}.txt">text</a>'
                f" — {escape(message.subject)}</li>"
            )
        (directory / "index.html").write_text(
            '<!doctype html><meta charset="utf-8"><title>E-maily</title>'
            f"<h1>E-maily MojeNajemne.cz</h1><ul>{''.join(links)}</ul>"
        )
        self.stdout.write(f"{len(sent)} e-mailů v {directory.resolve()}/index.html")
