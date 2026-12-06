"""Writes every e-mail of the app, filled with made-up data, as HTML and text files to look at.

    uv run python manage.py email_preview [--out DIR]

The data are created in a transaction that is rolled back, and nothing is sent.
"""

import datetime as dt
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management.base import BaseCommand
from django.db import transaction
from django.test.utils import override_settings
from django.utils.html import escape

from leasing.models import Lease, LeaseDocument, Property, Tenant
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
            document.title, b"%PDF-1.4 synthetic", [tenant.email, owner.email], org.name
        ),
    )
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
            (directory / f"{stem}.html").write_text(message.alternatives[0][0])
            (directory / f"{stem}.txt").write_text(
                f"Předmět: {message.subject}\nKomu: {', '.join(message.to)}\n"
                f"Přílohy: {', '.join(a[0] for a in message.attachments) or '-'}\n\n{message.body}"
            )
            links.append(
                f'<li><a href="{stem}.html">{escape(name)}</a> · <a href="{stem}.txt">text</a>'
                f" — {escape(message.subject)}</li>"
            )
        (directory / "index.html").write_text(
            '<!doctype html><meta charset="utf-8"><title>E-maily</title>'
            f"<h1>E-maily Moje nájemné</h1><ul>{''.join(links)}</ul>"
        )
        self.stdout.write(f"{len(sent)} e-mailů v {directory.resolve()}/index.html")
