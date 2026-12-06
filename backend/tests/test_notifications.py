"""Notifications (#44): tenant and manager e-mails, their settings, the log and reminders."""

import datetime as dt
import threading
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection

from banking import services as bank
from leasing.models import Tenant
from ledger.models import Charge, Payment
from notifications import services as notify
from notifications.models import Reminder, SentEmail
from organizations.models import Membership, Organization

from .bank_helpers import dns, notice
from .portal_helpers import synthetic_pdf, tenant_client

TODAY = dt.date(2026, 12, 6)


@pytest.fixture(autouse=True)
def setup(monkeypatch, settings, tmp_path, pilot):
    from banking import mail as bank_mail

    original = bank_mail.verified_domains
    monkeypatch.setattr(bank_mail, "verified_domains", lambda raw, dnsfunc=None: original(raw, dns))
    real = bank.timezone.localdate
    monkeypatch.setattr(
        bank.timezone, "localdate", lambda value=None, *a, **k: real(value) if value else TODAY
    )
    settings.MEDIA_ROOT = tmp_path
    settings.APP_BASE_URL = "http://app.test"
    pilot["user"].email = "spravce@pilot.test"
    pilot["user"].save()


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/{suffix}"


def to(address):
    return [m for m in mail.outbox if m.to == [address]]


JANA = "jana@example.test"
PETRA = "spravce@pilot.test"


def pay(p, capture, amount=10_000_00):
    with capture(execute=True):
        response = p["client"].post(
            url(p, "payments/"),
            {"lease": p["lease"].pk, "received_on": "2026-12-03", "amount": amount},
            format="json",
        )
    assert response.status_code == 201, response.data
    return response


def overdue_rent(p, due=dt.date(2026, 11, 15), amount=28_000_00):
    return Charge.objects.create(
        organization=p["org"],
        lease=p["lease"],
        kind=Charge.Kind.RENT,
        label="Nájemné",
        period=due.replace(day=1) + dt.timedelta(days=31),
        due_date=due,
        amount=amount,
    )


# Tenant e-mails --------------------------------------------------------------------------------


def test_payment_received_tells_what_remains(pilot, django_capture_on_commit_callbacks):
    p = pilot
    overdue_rent(p)
    pay(p, django_capture_on_commit_callbacks)
    (message,) = to(JANA)
    assert message.subject.startswith("Platba přijata: 10 000 Kč")
    assert "Zbývá zaplatit 18 000 Kč" in message.body
    assert f"/portal/{p['lease'].pk}#upozorneni" in message.body
    log = SentEmail.objects.get(kind="payment_received")
    assert (log.organization, log.lease, log.status) == (p["org"], p["lease"], "sent")


def test_tenant_and_organization_can_switch_it_off(pilot, django_capture_on_commit_callbacks):
    p = pilot
    Tenant.objects.filter(pk=p["tenant"].pk).update(notify_payment_received=False)
    pay(p, django_capture_on_commit_callbacks)
    assert not to(JANA)
    Tenant.objects.filter(pk=p["tenant"].pk).update(notify_payment_received=True)
    Organization.objects.filter(pk=p["org"].pk).update(notify_tenant_payment_received=False)
    pay(p, django_capture_on_commit_callbacks)
    assert not to(JANA)


def test_extra_charge_but_not_the_monthly_one(pilot, django_capture_on_commit_callbacks):
    p = pilot
    with django_capture_on_commit_callbacks(execute=True):
        response = p["client"].post(
            url(p, f"leases/{p['lease'].pk}/charges/"),
            {
                "kind": "one_off",
                "label": "Výměna zámku",
                "due_date": "2026-12-20",
                "amount": 1_500_00,
            },
            format="json",
        )
        assert response.status_code == 201, response.data
        p["client"].post(url(p, f"leases/{p['lease'].pk}/charges/generate/"), {"period": "2027-01"})
    assert [m.subject for m in to(JANA)] == ["Nový předpis: Výměna zámku · Byt 2B"]
    # The tenant cannot switch it off, so the e-mail offers no settings link.
    assert "Nastavení upozornění" not in to(JANA)[0].body


def test_failed_email_never_undoes_the_payment(pilot, django_capture_on_commit_callbacks):
    p = pilot
    with patch("mailing.EmailMultiAlternatives.send", side_effect=OSError("SMTP down")):
        pay(p, django_capture_on_commit_callbacks)
    assert Payment.objects.count() == 1
    log = SentEmail.objects.get()
    assert log.status == "failed" and "SMTP down" in log.error


# Manager e-mails -------------------------------------------------------------------------------


def ingest(p, capture, n=1, **kwargs):
    raw = notice(p["org"].inbound_address, message_id=f"<m{n}@x>", ref=f"7{n}", **kwargs)
    with capture(execute=True):
        return bank.ingest(raw)


def test_bank_notices_tell_managers_by_their_choice(pilot, django_capture_on_commit_callbacks):
    p = pilot
    ingest(p, django_capture_on_commit_callbacks, vs="777")  # Ke kontrole.
    assert [m.subject for m in to(PETRA)] == ["Platba ke kontrole: 28 000 Kč · Jana Nováková"]
    assert "/organizace/upozorneni" in to(PETRA)[0].body
    # Auto-credited: off by default for managers, the tenant gets her confirmation.
    ingest(p, django_capture_on_commit_callbacks, n=2)
    assert len(to(PETRA)) == 1 and len(to(JANA)) == 1
    Membership.objects.filter(user=p["user"]).update(
        notify_bank_auto=True, notify_bank_review=False
    )
    ingest(p, django_capture_on_commit_callbacks, n=3)
    # Unknown VS from an unknown account: to review, but Petra switched that off.
    ingest(p, django_capture_on_commit_callbacks, n=4, vs="778", counter_account="123457/0100")
    assert [m.subject.split(":")[0] for m in to(PETRA)] == [
        "Platba ke kontrole",
        "Připsáno automaticky",
    ]
    # The same notice again sends nothing.
    before = len(mail.outbox)
    ingest(p, django_capture_on_commit_callbacks, n=3)
    assert len(mail.outbox) == before


def test_tenant_declined_tells_the_manager(pilot, django_capture_on_commit_callbacks):
    p = pilot
    Tenant.objects.filter(pk=p["tenant"].pk).update(email=JANA)
    upload = p["client"].post(
        url(p, f"leases/{p['lease'].pk}/documents/"),
        {"file": SimpleUploadedFile("smlouva.pdf", synthetic_pdf()), "kind": "contract"},
        format="multipart",
    )
    doc = upload.data["id"]
    with django_capture_on_commit_callbacks(execute=True):
        p["client"].post(url(p, f"leases/{p['lease'].pk}/documents/{doc}/signature/"))
    tenant = tenant_client()
    with django_capture_on_commit_callbacks(execute=True):
        response = tenant.post(
            f"/api/portal/leases/{p['lease'].pk}/documents/{doc}/decline/",
            {"reason": "Chybí garáž."},
            "application/json",
        )
    assert response.status_code == 200
    (message,) = to(PETRA)
    assert message.subject.startswith("Podpis odmítnut") and "Chybí garáž." in message.body


# Settings --------------------------------------------------------------------------------------


def test_settings_owner_and_manager(pilot, outsider, django_user_model):
    p = pilot
    settings_url = url(p, "notifications/settings/")
    data = p["client"].get(settings_url).data
    assert data["mine"] == {
        "notify_bank_review": True,
        "notify_bank_auto": False,
        "notify_tenant_signed": True,
    }
    assert data["can_edit_organization"] is True
    response = p["client"].patch(
        settings_url + "update/",
        {"organization": {"notify_tenant_payment_received": False, "reminder_after_days": 10}},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["organization"]["notify_tenant_payment_received"] is False
    assert "notify_tenant_extra_charge" not in response.data["organization"]
    bad = p["client"].patch(
        settings_url + "update/", {"organization": {"reminder_after_days": 0}}, format="json"
    )
    assert bad.status_code == 400

    manager = django_user_model.objects.create_user("eva@pilot.test", "eva@pilot.test")
    Membership.objects.create(user=manager, organization=p["org"])
    from rest_framework.test import APIClient

    client = APIClient()
    client.force_authenticate(manager)
    forbidden = client.patch(
        settings_url + "update/", {"organization": {"reminders_enabled": False}}, format="json"
    )
    assert forbidden.status_code == 403
    mine = client.patch(
        settings_url + "update/", {"mine": {"notify_bank_auto": True}}, format="json"
    )
    assert mine.status_code == 200 and mine.data["mine"]["notify_bank_auto"] is True
    assert p["client"].get(settings_url).data["mine"]["notify_bank_auto"] is False
    assert outsider["client"].get(settings_url).status_code == 404


def test_portal_settings_show_only_what_the_organization_sends(
    pilot, django_capture_on_commit_callbacks
):
    p = pilot
    Tenant.objects.filter(pk=p["tenant"].pk).update(email=JANA)
    with django_capture_on_commit_callbacks(execute=True):
        p["client"].post(url(p, f"tenants/{p['tenant'].pk}/portal-invite/"))
    client = tenant_client()
    portal = f"/api/portal/leases/{p['lease'].pk}/notifications/"
    data = client.get(portal).json()
    # An extra charge always goes out (6. 12. 2026): the tenant cannot switch it off.
    assert [i["kind"] for i in data["items"]] == ["payment_received"]
    assert client.patch(portal, {"extra_charge": False}, "application/json").status_code == 400
    response = client.patch(portal, {"payment_received": False}, "application/json")
    assert response.json()["items"][0]["enabled"] is False
    tenant = p["client"].get(url(p, f"tenants/{p['tenant'].pk}/")).data
    assert tenant["notify_payment_received"] is False
    # Managers see the choice but cannot change it.
    p["client"].patch(
        url(p, f"tenants/{p['tenant'].pk}/"), {"notify_payment_received": True}, format="json"
    )
    assert Tenant.objects.get(pk=p["tenant"].pk).notify_payment_received is False
    Organization.objects.filter(pk=p["org"].pk).update(notify_tenant_payment_received=False)
    assert client.get(portal).json()["items"] == []
    hidden = client.patch(portal, {"payment_received": True}, "application/json")
    assert hidden.status_code == 400


def test_sent_emails_are_listed_per_organization(
    pilot, outsider, django_capture_on_commit_callbacks
):
    p = pilot
    with django_capture_on_commit_callbacks(execute=True):
        p["client"].post(url(p, f"tenants/{p['tenant'].pk}/portal-invite/"))
    pay(p, django_capture_on_commit_callbacks)
    emails = p["client"].get(url(p, "notifications/emails/")).data
    assert [e["kind"] for e in emails] == ["payment_received", "portal_invite"]
    assert emails[0]["lease"]["label"] == "Byt 2B (Jana Nováková)"
    other = outsider["client"].get(f"/api/orgs/{outsider['org'].pk}/notifications/emails/")
    assert other.data == []


# Reminders -------------------------------------------------------------------------------------


def enable_reminders(p):
    Organization.objects.filter(pk=p["org"].pk).update(reminders_enabled=True)
    p["org"].refresh_from_db()


def test_reminders_are_off_by_default(pilot):
    p = pilot
    assert Organization(name="Nová").reminders_enabled is False
    overdue_rent(p)
    assert notify.run_reminders(p["org"], TODAY) == {"created": 0, "sent": 0, "held": 0}
    assert notify.run_all(TODAY) == 0 and not Reminder.objects.exists()
    run = p["client"].post(url(p, "notifications/reminders/run/"))
    assert run.status_code == 409


def test_reminders_go_out_by_themselves_after_the_grace_period(
    pilot, django_capture_on_commit_callbacks
):
    p = pilot
    enable_reminders(p)
    overdue_rent(p, due=dt.date(2026, 12, 1))  # 5 days overdue: too early.
    assert notify.run_reminders(p["org"], TODAY)["sent"] == 0
    assert notify.run_reminders(p["org"], dt.date(2026, 12, 8)) == {
        "created": 1,
        "sent": 1,
        "held": 0,
    }
    (message,) = to(JANA)
    assert message.subject.startswith("Upomínka") and "28\u00a0000\u00a0Kč" in message.body
    reminder = Reminder.objects.get()
    assert reminder.status == "sent" and reminder.decided_by is None
    assert SentEmail.objects.filter(kind="reminder", lease=p["lease"]).count() == 1
    # The job runs every hour: within the repeat interval nothing more, after it again.
    assert notify.run_all(dt.date(2026, 12, 9)) == 0
    assert notify.run_reminders(p["org"], dt.date(2026, 12, 21))["sent"] == 1
    assert len(to(JANA)) == 2
    # Switched off: nothing more.
    Organization.objects.filter(pk=p["org"].pk).update(reminders_enabled=False)
    p["org"].refresh_from_db()
    assert notify.run_reminders(p["org"], dt.date(2027, 1, 30))["created"] == 0


def test_run_rechecks_the_debt_and_waits_for_the_bank_queue(pilot):
    p = pilot
    enable_reminders(p)
    overdue_rent(p)
    # A payment suggested for this lease waits in Ke kontrole: the reminder waits too.
    tx, _ = bank.ingest(notice(p["org"].inbound_address, message_id="<r1@x>", ref="61", sign=False))
    tx.suggested_lease = p["lease"]
    tx.save()
    assert notify.run_reminders(p["org"], TODAY) == {"created": 1, "sent": 0, "held": 1}
    held = Reminder.objects.get()
    assert held.status == "proposed" and "Platby a banka" in held.note and not to(JANA)
    listed = p["client"].get(url(p, "notifications/reminders/?open=1")).data
    assert [r["id"] for r in listed] == [str(held.pk)]
    kinds = [i["kind"] for i in p["client"].get(url(p, "overview/")).data["worklist"]]
    assert "reminder" in kinds

    # The manager records the payment as rent: the next run finds no debt.
    tx.status = "ignored"
    tx.save()
    Payment.objects.create(
        organization=p["org"], lease=p["lease"], received_on=TODAY, amount=28_000_00
    )
    assert notify.run_reminders(p["org"], TODAY)["sent"] == 0
    assert Reminder.objects.get().status == "paid" and not to(JANA)
    # The lease detail shows the history.
    history = p["client"].get(url(p, f"notifications/reminders/?lease={p['lease'].pk}")).data
    assert [r["status"] for r in history] == ["paid"]


def test_run_now_button(pilot, django_capture_on_commit_callbacks):
    p = pilot
    enable_reminders(p)
    overdue_rent(p)
    data = p["client"].post(url(p, "notifications/reminders/run/")).data
    assert data == {"created": 1, "sent": 1, "held": 0} and len(to(JANA)) == 1


def test_failed_and_unclear_reminders_wait_for_the_manager(pilot):
    p = pilot
    enable_reminders(p)
    overdue_rent(p)
    with patch("mailing.EmailMultiAlternatives.send", side_effect=OSError("SMTP down")):
        assert notify.run_reminders(p["org"], TODAY)["sent"] == 0
    reminder = Reminder.objects.get()
    assert reminder.status == "failed" and "SMTP down" in reminder.note
    # Not retried by the job (the mail server may have taken it after all).
    assert notify.run_reminders(p["org"], TODAY) == {"created": 0, "sent": 0, "held": 0}
    kinds = [i["kind"] for i in p["client"].get(url(p, "overview/")).data["worklist"]]
    assert "reminder" in kinds
    # The manager sends it again, or dismisses it.
    data = p["client"].post(url(p, f"notifications/reminders/{reminder.pk}/send/")).data
    assert data["status"] == "sent"
    # An unclear outcome (the process died while sending) is confirmed by hand, not resent.
    Reminder.objects.filter(pk=reminder.pk).update(status="sending")
    data = p["client"].post(url(p, f"notifications/reminders/{reminder.pk}/mark-sent/")).data
    assert data["status"] == "sent"
    Reminder.objects.filter(pk=reminder.pk).update(status="failed")
    data = p["client"].post(url(p, f"notifications/reminders/{reminder.pk}/dismiss/")).data
    assert data["status"] == "dismissed"


@pytest.mark.django_db(transaction=True)
def test_two_runs_at_once_send_one_reminder(pilot):
    p = pilot
    enable_reminders(p)
    overdue_rent(p)
    errors = []

    def run():
        try:
            notify.run_reminders(p["org"], TODAY)
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert Reminder.objects.get().status == "sent"
    assert len(to(JANA)) == 1


def test_tenant_without_email_gets_no_reminder(pilot):
    p = pilot
    enable_reminders(p)
    Tenant.objects.filter(pk=p["tenant"].pk).update(email="")
    overdue_rent(p)
    assert notify.run_reminders(p["org"], TODAY)["created"] == 0
