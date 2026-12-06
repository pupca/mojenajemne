"""Jistota (#42): entry, receipt, return, outside the balance, overview, portal and bank."""

import datetime as dt
import threading

import pytest
from django.db import connection

from banking import services as bank
from banking.models import BankTransaction
from ledger.models import Deposit, Payment
from ledger.overview import overview

from .bank_helpers import dns, notice
from .portal_helpers import tenant_client

KC = 100
TODAY = dt.date(2026, 12, 6)


@pytest.fixture(autouse=True)
def test_dns(monkeypatch):
    from banking import mail

    original = mail.verified_domains
    monkeypatch.setattr(mail, "verified_domains", lambda raw, dnsfunc=None: original(raw, dns))


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(bank.timezone, "localdate", lambda: TODAY)


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/{suffix}"


def deposits_url(p, lease=None, suffix=""):
    return url(p, f"leases/{(lease or p['lease']).pk}/deposits/{suffix}")


def add_deposit(p, amount=50_000 * KC, due="2026-06-01"):
    response = p["client"].post(deposits_url(p), {"amount": amount, "due_date": due}, format="json")
    assert response.status_code == 201, response.data
    return response.data


def ingest(p, n=1, **kwargs):
    raw = notice(p["org"].inbound_address, message_id=f"<d{n}@x>", ref=f"9{n}", **kwargs)
    return bank.ingest(raw)[0]


# Entry -----------------------------------------------------------------------------------------


def test_new_lease_asks_for_the_deposit(pilot):
    p = pilot
    payload = {
        "new_property": {"name": "Byt 3C", "address": "Nová 5", "kind": "flat"},
        "tenant": p["tenant"].pk,
        "start_date": "2027-01-01",
        "deposit": {"amount": 40_000 * KC},
    }
    response = p["client"].post(url(p, "leases/"), payload, format="json")
    assert response.status_code == 201, response.data
    deposit = Deposit.objects.get(lease_id=response.data["id"])
    assert (deposit.amount, deposit.due_date) == (40_000 * KC, dt.date(2027, 1, 1))
    # A draft with an unpaid deposit can still be deleted, the deposit with it.
    deleted = p["client"].delete(url(p, f"leases/{response.data['id']}/"))
    assert deleted.status_code == 204 and not Deposit.objects.exists()
    bad = p["client"].post(url(p, "leases/"), {**payload, "deposit": {"amount": 0}}, format="json")
    assert bad.status_code == 400 and "deposit" in bad.data


def test_one_deposit_per_lease_editable_until_received(pilot):
    p = pilot
    deposit = add_deposit(p)
    assert deposit["status"] == "pending" and deposit["from_bank"] is False
    again = p["client"].post(deposits_url(p), {"amount": 1}, format="json")
    assert again.status_code == 409
    item = deposits_url(p, suffix=f"{deposit['id']}/")
    assert p["client"].patch(item, {"amount": 45_000 * KC}, format="json").status_code == 200
    received = p["client"].patch(item, {"received_on": "2026-06-03"}, format="json")
    assert received.data["status"] == "received"
    changed = p["client"].patch(item, {"amount": 1}, format="json")
    assert changed.status_code == 400 and "Přijatou jistotu" in changed.data["amount"][0]
    assert p["client"].delete(item).status_code == 409
    # The lease with a received deposit cannot be deleted any more.
    locks = p["client"].get(url(p, f"leases/{p['lease'].pk}/")).data["locks"]
    assert locks["delete"]


def test_return_rules(pilot):
    p = pilot
    item = deposits_url(p, suffix=f"{add_deposit(p)['id']}/")
    early = p["client"].patch(
        item, {"returned_on": "2026-12-01", "returned_amount": 50_000 * KC}, format="json"
    )
    assert early.status_code == 400 and "jen přijatou" in early.data["returned_on"][0]
    p["client"].patch(item, {"received_on": "2026-06-03"}, format="json")
    before = p["client"].patch(
        item, {"returned_on": "2026-06-01", "returned_amount": 50_000 * KC}, format="json"
    )
    assert before.status_code == 400
    more = p["client"].patch(
        item, {"returned_on": "2026-12-01", "returned_amount": 60_000 * KC}, format="json"
    )
    assert more.status_code == 400 and "returned_amount" in more.data
    less = p["client"].patch(
        item, {"returned_on": "2026-12-01", "returned_amount": 40_000 * KC}, format="json"
    )
    assert less.status_code == 400 and "return_note" in less.data
    done = p["client"].patch(
        item,
        {
            "returned_on": "2026-12-01",
            "returned_amount": 40_000 * KC,
            "return_note": "Oprava podlahy",
        },
        format="json",
    )
    assert done.status_code == 200 and done.data["status"] == "returned"


def test_deposit_is_outside_the_balance(pilot):
    p = pilot
    item = deposits_url(p, suffix=f"{add_deposit(p)['id']}/")
    p["client"].patch(item, {"received_on": "2026-06-03"}, format="json")
    balance = p["client"].get(url(p, f"leases/{p['lease'].pk}/charges/balance/")).data
    assert (balance["paid"], balance["credit"]) == (0, 0)
    assert balance["deposits"][0]["received_on"] == "2026-06-03"


# Overview and portal ---------------------------------------------------------------------------


def test_overview_lists_unpaid_deposits(pilot):
    p = pilot
    item = deposits_url(p, suffix=f"{add_deposit(p, due='2026-12-01')['id']}/")
    found = [i for i in overview(p["org"].pk, TODAY, TODAY)["worklist"] if i["kind"] == "deposit"]
    assert len(found) == 1 and found[0]["amount"] == 50_000 * KC and found[0]["days"] == 5
    p["client"].patch(item, {"received_on": "2026-12-03"}, format="json")
    kinds = [i["kind"] for i in overview(p["org"].pk, TODAY, TODAY)["worklist"]]
    assert "deposit" not in kinds


def test_portal_shows_the_deposit_with_qr(pilot, django_capture_on_commit_callbacks):
    p = pilot
    add_deposit(p)
    with django_capture_on_commit_callbacks(execute=True):
        p["client"].post(url(p, f"tenants/{p['tenant'].pk}/portal-invite/"))
    client = tenant_client()
    data = client.get(f"/api/portal/leases/{p['lease'].pk}/").json()["deposit"]
    assert data["status"] == "pending" and data["amount"] == 50_000 * KC
    assert "AM:50000.00" in data["qr_payment"] and "X-VS:2026002" in data["qr_payment"]
    Deposit.objects.update(received_on=dt.date(2026, 6, 3))
    data = client.get(f"/api/portal/leases/{p['lease'].pk}/").json()["deposit"]
    assert data["status"] == "received" and data["qr_payment"] is None


# Bank ------------------------------------------------------------------------------------------


def test_bank_payment_of_the_deposit_amount_is_the_deposit(pilot):
    p = pilot
    add_deposit(p)
    tx = ingest(p, amount="50 000,00")  # VS of the lease, the exact deposit amount.
    assert tx.status == "matched" and tx.auto and tx.payment is None
    deposit = Deposit.objects.get()
    assert tx.deposit == deposit and deposit.received_on == dt.date(2026, 12, 5)
    assert "jistotě" in tx.reason and not Payment.objects.exists()
    # Rent from the same account goes to the balance as before.
    rent = ingest(p, n=2, amount="28 000,00")
    assert rent.payment.lease == p["lease"]
    listed = p["client"].get(url(p, "bank/transactions/")).data
    assert {t["as_deposit"] for t in listed} == {True, False}


def test_unmatch_deposit_and_record_it_manually(pilot):
    p = pilot
    add_deposit(p)
    tx = ingest(p, amount="50 000,00")
    response = p["client"].post(url(p, f"bank/transactions/{tx.pk}/unmatch/"))
    assert response.status_code == 200 and response.data["status"] == "review"
    assert Deposit.objects.get().received_on is None
    response = p["client"].post(
        url(p, f"bank/transactions/{tx.pk}/deposit/"), {"lease": p["lease"].pk}, format="json"
    )
    assert response.status_code == 200 and response.data["as_deposit"] is True
    assert Deposit.objects.get().received_on == dt.date(2026, 12, 5)
    # A received deposit from the bank cannot be undone by editing the date.
    item = deposits_url(p, suffix=f"{Deposit.objects.get().pk}/")
    assert p["client"].patch(item, {"received_on": None}, format="json").status_code == 400


def test_manual_deposit_needs_the_exact_amount(pilot):
    p = pilot
    tx = ingest(p, vs="777", amount="10 000,00")
    no_deposit = p["client"].post(
        url(p, f"bank/transactions/{tx.pk}/deposit/"), {"lease": p["lease"].pk}, format="json"
    )
    assert no_deposit.status_code == 409 and "nemá jistotu" in no_deposit.data["detail"]
    add_deposit(p)
    wrong = p["client"].post(
        url(p, f"bank/transactions/{tx.pk}/deposit/"), {"lease": p["lease"].pk}, format="json"
    )
    assert wrong.status_code == 409 and "liší" in wrong.data["detail"]
    assert BankTransaction.objects.get().status == "review"


def test_other_organization_cannot_touch_the_deposit(pilot, outsider):
    p = pilot
    deposit = add_deposit(p)
    foreign = f"/api/orgs/{outsider['org'].pk}/leases/{p['lease'].pk}/deposits/{deposit['id']}/"
    assert outsider["client"].patch(foreign, {"amount": 1}, format="json").status_code == 404
    tx = ingest(p, vs="777", amount="50 000,00")
    other = f"/api/orgs/{outsider['org'].pk}/bank/transactions/{tx.pk}/deposit/"
    assert outsider["client"].post(other, {"lease": p["lease"].pk}).status_code == 404


@pytest.mark.django_db(transaction=True)
def test_two_notices_of_the_deposit_receive_it_once(pilot):
    """The same amount twice (two transfers): the second one is rent, never a second receipt."""
    p = pilot
    Deposit.objects.create(organization=p["org"], lease=p["lease"], amount=50_000 * KC)
    raws = [
        notice(p["org"].inbound_address, message_id=f"<c{i}@x>", ref=f"8{i}", amount="50 000,00")
        for i in range(2)
    ]
    errors = []

    def run(raw):
        try:
            bank.ingest(raw)
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(raw,)) for raw in raws]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    txs = list(BankTransaction.objects.all())
    assert len(txs) == 2
    assert sum(1 for t in txs if t.deposit_id) == 1
    assert Deposit.objects.get().received_on == dt.date(2026, 12, 5)
    assert not errors
    assert Payment.objects.count() == 1  # The other transfer is rent.
