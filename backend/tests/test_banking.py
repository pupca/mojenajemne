"""Bank notices: parsing, origin, routing, deduplication, matching and confirming."""

import datetime as dt

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile

from banking import accounts, airbank, services
from banking.models import BankTransaction
from ledger.models import Payment

from .bank_helpers import dns, notice, notice_body


@pytest.fixture(autouse=True)
def test_dns(monkeypatch):
    """Every DKIM check in these tests uses the test key, never the real DNS."""
    from banking import mail

    original = mail.verified_domains
    monkeypatch.setattr(mail, "verified_domains", lambda raw, dnsfunc=None: original(raw, dns))


def address(p):
    return p["org"].inbound_address


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/bank/{suffix}"


# Parsing -------------------------------------------------------------------------------------


def test_parses_incoming_and_outgoing_notices():
    n = airbank.parse("Zvýšení zůstatku na účtu Běžný účet", notice_body(amount="9 500,50"))
    assert (n.direction, n.amount, n.variable_symbol, n.counter_name) == (
        "in",
        950050,
        "2026002",
        "Jana Nováková",
    )
    assert n.booked_on == dt.date(2026, 12, 5) and n.bank_reference == "100000000001"
    n = airbank.parse("Zvýšení zůstatku na účtu", notice_body(vs=""))
    assert n.variable_symbol == ""
    n = airbank.parse(
        "Snížení zůstatku na účtu",
        notice_body(direction="out", counter="Řehoř Šťastný", counter_account="19-123/0100"),
    )
    assert (n.direction, n.counter_name, n.counter_account) == (
        "out",
        "Řehoř Šťastný",
        "19-123/0100",
    )
    with pytest.raises(airbank.NotRecognized):
        airbank.parse("Výpis z účtu", notice_body())
    with pytest.raises(airbank.NotRecognized):
        airbank.parse("Zvýšení zůstatku", "Dobrý den, nic tu není.")


def test_account_numbers_compare_without_zeros_and_spaces():
    assert accounts.normalize(" 000019-0002000145399 / 0800") == "19-2000145399/0800"
    assert accounts.normalize("2000145399/0300") == "2000145399/0300"


# Ingesting -----------------------------------------------------------------------------------


def test_routes_by_address_and_credits_the_lease_by_vs(pilot):
    p = pilot
    tx, created = services.ingest(notice(address(p)))
    assert created and tx.organization == p["org"] and tx.verified
    assert tx.status == "matched" and tx.auto and tx.payment.lease == p["lease"]
    assert tx.decided_by is None and tx.payment.recorded_by is None
    assert tx.amount == 28_000_00 and "Připsáno podle VS 2026002 ke smlouvě Byt 2B" in tx.reason
    # The same e-mail again, or the same bank transaction under another Message-ID: no duplicate.
    assert services.ingest(notice(address(p)))[1] is False
    assert services.ingest(notice(address(p), message_id="<other@x>"))[1] is False
    assert BankTransaction.objects.count() == 1 and Payment.objects.count() == 1


def test_unknown_address_and_other_banks_are_rejected(pilot):
    with pytest.raises(services.BankError, match="adresu žádné organizace"):
        services.ingest(notice("neznama@avize.localhost"))
    with pytest.raises(services.BankError, match="podporované banky"):
        services.ingest(notice(address(pilot), sign=False, sender="info@banka.example"))


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"tamper": True}, "nemá platný podpis banky"),
        ({"sign": False}, "nemá platný podpis banky"),  # Only a From header saying Air Bank.
        ({"own": "1000000005/3030"}, "který není u žádné smlouvy"),
        ({"vs": "777"}, "VS 777 nepatří žádné smlouvě"),
        ({"vs": ""}, "Platba bez VS a účet plátce neznáme"),
    ],
)
def test_doubtful_notices_wait_for_the_manager(pilot, kwargs, reason):
    tx, _ = services.ingest(notice(address(pilot), **kwargs))
    assert tx.status == "review" and reason in tx.reason
    assert not Payment.objects.exists()


@pytest.mark.parametrize("sign", [True, False])
def test_outgoing_payments_are_ignored_without_e_mail(
    pilot, sign, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        tx, _ = services.ingest(notice(address(pilot), direction="out", sign=sign))
    assert tx.status == "ignored" and tx.decided_at and tx.decided_by is None
    assert tx.reason == "Odchozí platba, s nájmem nesouvisí."
    assert not mail.outbox and not Payment.objects.exists()
    assert pilot["client"].get(url(pilot, "transactions/?open=1")).data == []


def test_ignore_all_takes_only_open_payments_of_the_organization(pilot, outsider):
    p = pilot
    first, _ = services.ingest(notice(address(p), vs="777"))
    second, _ = services.ingest(notice(address(p), vs="778", message_id="<n2@x>", ref="2"))
    matched, _ = services.ingest(notice(address(p), message_id="<n3@x>", ref="3"))
    foreign, _ = services.ingest(notice(address(outsider), vs="777", message_id="<n4@x>", ref="4"))
    ids = [str(x.pk) for x in (first, second, matched, foreign)]
    assert (
        p["client"].post(url(p, "transactions/ignore_all/"), {"ids": []}, format="json").status_code
        == 400
    )
    bad = p["client"].post(url(p, "transactions/ignore_all/"), {"ids": ["12"]}, format="json")
    assert bad.status_code == 400
    done = p["client"].post(url(p, "transactions/ignore_all/"), {"ids": ids}, format="json")
    assert done.status_code == 200 and done.data == {"ignored": 2}
    statuses = dict(BankTransaction.objects.values_list("pk", "status"))
    assert [statuses[x.pk] for x in (first, second, matched, foreign)] == [
        "ignored",
        "ignored",
        "matched",
        "review",
    ]
    assert BankTransaction.objects.get(pk=first.pk).decided_by == p["user"]
    assert p["client"].get(url(p, "transactions/?open=1")).data == []


def test_payer_account_from_history(pilot):
    p = pilot
    Payment.objects.create(
        organization=p["org"],
        lease=p["lease"],
        received_on=dt.date(2026, 11, 5),
        amount=100_00,
        counter_account="2000145399/0300",
    )
    tx, _ = services.ingest(notice(address(p), vs=""))
    assert tx.status == "matched" and tx.payment.lease == p["lease"]
    assert "Platba bez VS, připsáno podle účtu plátce ke smlouvě Byt 2B" in tx.reason
    # An unknown VS from a known account: credited by the account, the reason says so.
    tx, _ = services.ingest(notice(address(p), message_id="<n2@x>", ref="2", vs="999"))
    assert tx.status == "matched" and tx.payment.lease == p["lease"]
    assert tx.reason.startswith("VS 999 nepatří žádné smlouvě, připsáno podle účtu plátce")


# API -----------------------------------------------------------------------------------------


def test_upload_confirm_and_balance(pilot):
    p = pilot
    raw = notice("someone@example.test", vs="")
    upload = SimpleUploadedFile("avizo.eml", raw, "message/rfc822")
    response = p["client"].post(url(p, "transactions/upload/"), {"file": upload})
    assert response.status_code == 201 and response.data["created"] is True
    assert response.data["status"] == "review" and response.data["auto"] is False
    tx_id = response.data["id"]
    assert [t["id"] for t in p["client"].get(url(p, "transactions/?open=1")).data] == [tx_id]

    response = p["client"].post(
        url(p, f"transactions/{tx_id}/confirm/"), {"lease": p["lease"].pk}, format="json"
    )
    assert response.status_code == 200 and response.data["status"] == "matched"
    assert response.data["auto"] is False and response.data["lease"]["label"] == (
        "Byt 2B (Jana Nováková)"
    )
    payment = Payment.objects.get()
    assert (payment.lease, payment.amount, payment.source) == (p["lease"], 28_000_00, "bank")
    assert payment.received_on == dt.date(2026, 12, 5) and "kód 100000000001" in payment.note
    again = p["client"].post(
        url(p, f"transactions/{tx_id}/confirm/"), {"lease": p["lease"].pk}, format="json"
    )
    assert again.status_code == 409 and Payment.objects.count() == 1
    assert p["client"].get(url(p, "transactions/?open=1")).data == []
    assert p["client"].get(url(p, "transactions/")).data[0]["lease"]["id"] == p["lease"].pk


def test_ignore_reopen_and_choose_another_lease(pilot):
    p = pilot
    tx, _ = services.ingest(notice(address(p), vs=""))
    assert p["client"].post(url(p, f"transactions/{tx.pk}/confirm/")).status_code == 400
    bad = p["client"].post(url(p, f"transactions/{tx.pk}/confirm/"), {"lease": "12"}, format="json")
    assert bad.status_code == 400
    assert p["client"].post(url(p, f"transactions/{tx.pk}/ignore/")).data["status"] == "ignored"
    assert p["client"].post(url(p, f"transactions/{tx.pk}/reopen/")).data["status"] == "review"
    response = p["client"].post(
        url(p, f"transactions/{tx.pk}/confirm/"), {"lease": p["lease"].pk}, format="json"
    )
    assert response.status_code == 200 and response.data["lease"]["id"] == p["lease"].pk


def test_upload_rejects_other_files(pilot):
    p = pilot
    bad = SimpleUploadedFile("x.eml", b"Subject: ahoj\r\n\r\nnic", "message/rfc822")
    response = p["client"].post(url(p, "transactions/upload/"), {"file": bad})
    assert response.status_code == 400 and "podporované banky" in response.data["file"][0]


def test_other_organizations_cannot_see_or_confirm(pilot, outsider):
    p = pilot
    tx, _ = services.ingest(notice(address(p), vs="777"))
    assert outsider["client"].get(url(p, "transactions/")).status_code == 404
    other = f"/api/orgs/{outsider['org'].pk}/bank/transactions/{tx.pk}/confirm/"
    assert outsider["client"].post(other).status_code == 404
    unmatch = f"/api/orgs/{outsider['org'].pk}/bank/transactions/{tx.pk}/unmatch/"
    assert outsider["client"].post(unmatch).status_code == 404
    assert not Payment.objects.exists()


def test_inbound_address_and_regenerate(pilot):
    p = pilot
    data = p["client"].get(url(p, "inbound/")).data
    assert data["address"].endswith("@avize.localhost") and str(p["org"].pk) not in data["address"]
    assert data["accounts"] == ["19-2000145399/0800"]
    new = p["client"].post(url(p, "inbound/regenerate/")).data["address"]
    assert new != data["address"]
    # The old address no longer reaches the organization.
    with pytest.raises(services.BankError):
        services.ingest(notice(data["address"]))


# Mailbox -------------------------------------------------------------------------------------


class FakeImap:
    """Just enough IMAP: messages by UID, MOVE into folders."""

    def __init__(self, messages):
        self.messages = dict(enumerate(messages, start=1))
        self.folders = {"Zpracovano": [], "Nerozpoznano": []}
        self.logged_out = False

    def create(self, folder):
        return "NO", [b"exists"]

    def select(self, folder):
        return "OK", [str(len(self.messages)).encode()]

    def uid(self, command, *args):
        if command == "SEARCH":
            return "OK", [b" ".join(str(u).encode() for u in self.messages)]
        if command == "FETCH":
            return "OK", [(b"1 (BODY[] {n}", self.messages[int(args[0])]), b")"]
        if command == "MOVE":
            self.folders[args[1]].append(self.messages.pop(int(args[0])))
            return "OK", [b""]
        raise AssertionError(command)

    def logout(self):
        self.logged_out = True


def test_fetch_from_mailbox(pilot):
    from banking import imap

    p = pilot
    client = FakeImap(
        [
            notice(address(p)),
            notice(address(p)),  # The same notice delivered twice.
            b"Subject: newsletter\r\nFrom: shop@example.test\r\n\r\nSleva!",
        ]
    )
    assert imap.fetch(client) == {"new": 1, "known": 1, "failed": 1}
    assert len(client.folders["Zpracovano"]) == 2 and len(client.folders["Nerozpoznano"]) == 1
    assert client.messages == {} and client.logged_out
    assert BankTransaction.objects.get().status == "matched"


def test_fetch_does_nothing_without_a_mailbox(settings):
    from banking import imap

    settings.BANK_IMAP_HOST = ""
    assert imap.fetch() == {"new": 0, "known": 0, "failed": 0}


# Inbox directory (Amazon SES → S3 → server) ---------------------------------------------------


def test_fetch_from_inbox_directory(pilot, tmp_path):
    from banking import inbox

    p = pilot
    new = tmp_path / "new"
    new.mkdir()
    (new / "a").write_bytes(notice(address(p)))
    (new / "b").write_bytes(notice(address(p)))  # The same notice delivered twice.
    (new / "c").write_bytes(b"Subject: newsletter\r\nFrom: shop@example.test\r\n\r\nSleva!")
    # SES writes a setup notification when the rule is created; it is not a notice.
    (new / "AMAZON_SES_SETUP_NOTIFICATION").write_bytes(b"Subject: setup\r\n\r\nOK")

    assert inbox.fetch(tmp_path) == {"new": 1, "known": 1, "failed": 2}
    assert sorted(f.name for f in (tmp_path / "done").iterdir()) == ["a", "b"]
    assert sorted(f.name for f in (tmp_path / "failed").iterdir()) == [
        "AMAZON_SES_SETUP_NOTIFICATION",
        "c",
    ]
    assert not list(new.iterdir()) and not list((tmp_path / "processing").iterdir())
    assert BankTransaction.objects.get().status == "matched"
    # Running again finds nothing new.
    assert inbox.fetch(tmp_path) == {"new": 0, "known": 0, "failed": 0}


def test_inbox_retries_files_left_by_a_crash_and_prunes_old_ones(pilot, tmp_path):
    import os
    import time

    from banking import inbox

    p = pilot
    for name in ("new", "processing", "done", "failed"):
        (tmp_path / name).mkdir()
    stuck = tmp_path / "processing" / "stuck"
    stuck.write_bytes(notice(address(p)))
    old_done = tmp_path / "done" / "old"
    old_done.write_bytes(b"x")
    recent_failed = tmp_path / "failed" / "recent"
    recent_failed.write_bytes(b"x")
    two_hours_ago = time.time() - 2 * 3600
    os.utime(stuck, (two_hours_ago, two_hours_ago))
    long_ago = time.time() - 31 * 86400
    os.utime(old_done, (long_ago, long_ago))
    os.utime(recent_failed, (long_ago, long_ago))  # Failed files are kept 90 days.

    assert inbox.fetch(tmp_path) == {"new": 1, "known": 0, "failed": 0}
    assert (tmp_path / "done" / "stuck").exists()
    assert not old_done.exists() and recent_failed.exists()


def test_inbox_does_nothing_until_configured(settings):
    from banking import inbox

    settings.BANK_INBOX_DIR = ""
    assert inbox.fetch() == {"new": 0, "known": 0, "failed": 0}


def test_task_combines_inbox_and_mailbox(pilot, tmp_path, settings):
    from banking.tasks import fetch_notices

    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "a").write_bytes(notice(address(pilot)))
    settings.BANK_INBOX_DIR = str(tmp_path)
    settings.BANK_IMAP_HOST = ""
    assert fetch_notices() == {"new": 1, "known": 0, "failed": 0}
