"""Administrace → Avíza (#94): refused notices, their source and reprocessing, per-org health."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from administration.models import AuditEntry
from banking import imap, inbox
from banking.models import BankTransaction, RejectedNotice
from organizations.models import Organization

from .bank_helpers import dns, notice
from .test_banking import FakeImap

URL = "/api/admin/bank/"
SPAM = b"Subject: newsletter\r\nFrom: shop@example.test\r\n\r\nSleva!"


@pytest.fixture(autouse=True)
def test_dns(monkeypatch):
    from banking import mail

    original = mail.verified_domains
    monkeypatch.setattr(mail, "verified_domains", lambda raw, dnsfunc=None: original(raw, dns))


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return {"user": user, "client": client}


def test_only_a_superadmin_sees_notices(pilot, outsider, admin, tmp_path):
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "x").write_bytes(SPAM)
    inbox.fetch(tmp_path)
    rejected = RejectedNotice.objects.get()
    for client in (pilot["client"], outsider["client"]):
        assert client.get(URL).status_code == 404
        assert client.get(f"{URL}{rejected.pk}/source/").status_code == 404
        assert client.post(f"{URL}{rejected.pk}/reprocess/").status_code == 404
    assert admin["client"].get(f"{URL}nesmysl/source/").status_code == 404
    assert not AuditEntry.objects.exists()


def test_refused_notices_are_recorded_once_from_both_sources(pilot, admin, tmp_path):
    new = tmp_path / "new"
    new.mkdir()
    (new / "a").write_bytes(SPAM)
    (new / "b").write_bytes(SPAM)  # The same message twice.
    unknown = notice("neznamy@avize.localhost", message_id="<u1@x>")
    (new / "c").write_bytes(unknown)
    assert inbox.fetch(tmp_path)["failed"] == 3
    imap.fetch(FakeImap([SPAM]))  # And once more through the mailbox.
    assert RejectedNotice.objects.count() == 2
    spam = RejectedNotice.objects.get(subject="newsletter")
    assert spam.source == "inbox" and "žádné organizace" in spam.reason
    assert spam.organization is None
    assert RejectedNotice.objects.filter(subject__startswith="Zvýšení").count() == 1

    data = admin["client"].get(URL).data
    assert len(data["rejected"]) == 2 and data["unassigned"] == 2
    pilot_row = next(o for o in data["organizations"] if o["name"] == "Pilot")
    assert pilot_row["rejected"] == 0 and pilot_row["last_notice"] is None


def test_source_view_is_audited(pilot, admin, tmp_path):
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "x").write_bytes(SPAM)
    inbox.fetch(tmp_path)
    rejected = RejectedNotice.objects.get()
    response = admin["client"].get(f"{URL}{rejected.pk}/source/")
    assert response.status_code == 200 and "Sleva!" in response.data["raw"]
    entry = AuditEntry.objects.get()
    assert entry.action == "view_notice" and "newsletter" in entry.detail


def test_reprocess_after_resume_is_safe_and_audited(pilot, admin, tmp_path):
    org = pilot["org"]
    Organization.objects.filter(pk=org.pk).update(suspended_at=timezone.now())
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "x").write_bytes(notice(org.inbound_address))
    inbox.fetch(tmp_path)
    rejected = RejectedNotice.objects.get()
    assert rejected.organization_id == org.pk and "pozastavená" in rejected.reason

    url = f"{URL}{rejected.pk}/reprocess/"
    still = admin["client"].post(url).data
    assert still["processed"] is False and still["notice"]["resolved_at"] is None

    Organization.objects.filter(pk=org.pk).update(suspended_at=None)
    done = admin["client"].post(url).data
    assert done["processed"] is True and done["notice"]["resolved_at"]
    assert done["notice"]["transaction"]["status_label"] == "Spárováno"
    again = admin["client"].post(url).data  # Repeating creates nothing new.
    assert again["processed"] is True and BankTransaction.objects.count() == 1
    actions = list(AuditEntry.objects.values_list("action", "detail").order_by("created_at"))
    assert [a for a, _ in actions] == ["reprocess_notice"] * 3
    assert actions[0][1].startswith("Znovu odmítnuto") and actions[2][1].startswith("Už načtené")

    data = admin["client"].get(URL).data
    assert data["rejected"] == []
    assert [n["id"] for n in admin["client"].get(URL, {"resolved": 1}).data["rejected"]] == [
        rejected.pk
    ]
    row = next(o for o in data["organizations"] if o["name"] == "Pilot")
    assert row["last_notice"] and row["stale"] is False and row["rejected"] == 1


def test_stale_and_review_counts_per_organization(pilot, admin, tmp_path):
    (tmp_path / "new").mkdir()
    unsigned = notice(pilot["org"].inbound_address, sign=False, vs="")
    (tmp_path / "new" / "x").write_bytes(unsigned)
    inbox.fetch(tmp_path)
    tx = BankTransaction.objects.get()
    BankTransaction.objects.filter(pk=tx.pk).update(
        received_at=timezone.now() - dt.timedelta(days=20)
    )
    row = next(o for o in admin["client"].get(URL).data["organizations"] if o["name"] == "Pilot")
    assert row["stale"] is True and row["review"] == 1 and row["unverified"] == 1
