"""Automatic crediting of bank notices (#77): by VS, by the payer's account, by debt."""

import datetime as dt
import threading

import pytest
from django.db import connection

from banking import accounts, services
from banking.models import BankTransaction
from leasing.models import Lease, Tenant
from ledger.models import Charge, Payment

from .bank_helpers import dns, notice

PAYER = "2000145399/0300"  # The payer account in the synthetic notices.
TODAY = dt.date(2026, 12, 6)


@pytest.fixture(autouse=True)
def test_dns(monkeypatch):
    from banking import mail

    original = mail.verified_domains
    monkeypatch.setattr(mail, "verified_domains", lambda raw, dnsfunc=None: original(raw, dns))


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(services.timezone, "localdate", lambda: TODAY)


def ingest(p, n=1, **kwargs):
    return services.ingest(
        notice(p["org"].inbound_address, message_id=f"<n{n}@x>", ref=str(n), **kwargs)
    )[0]


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/{suffix}"


def second_lease(p, vs="2026003", tenant=None):
    """Parking G12 for the same tenant (#46), paid to the same account."""
    return Lease.objects.create(
        organization=p["org"],
        property=p["parking"],
        tenant=tenant or p["tenant"],
        start_date=dt.date(2026, 6, 1),
        status=Lease.Status.ACTIVE,
        variable_symbol=vs,
        bank_account="19-2000145399/0800",
    )


def charge(lease, due, amount):
    return Charge.objects.create(
        organization=lease.organization,
        lease=lease,
        kind=Charge.Kind.RENT,
        label="Nájemné",
        period=due.replace(day=1),
        due_date=due,
        amount=amount,
    )


# The tenant's payer account ------------------------------------------------------------------


def test_iban_is_compared_as_a_czech_account():
    assert accounts.normalize("CZ65 0800 0000 1920 0014 5399") == "19-2000145399/0800"
    assert accounts.normalize("cz6508000000192000145399") == "19-2000145399/0800"
    # A bad check digit is not an IBAN: kept as typed, never equal to the account.
    assert accounts.normalize("CZ66 0800 0000 1920 0014 5399") != "19-2000145399/0800"


def test_tenant_payment_account_is_optional_and_normalized(pilot):
    p = pilot
    tenant_url = url(p, f"tenants/{p['tenant'].pk}/")
    response = p["client"].patch(
        tenant_url, {"payment_account": " CZ65 0800 0000 1920 0014 5399 "}, format="json"
    )
    assert response.status_code == 200 and response.data["payment_account"] == "19-2000145399/0800"
    response = p["client"].patch(tenant_url, {"payment_account": "124/0800"}, format="json")
    assert response.status_code == 400 and "modulo 11" in response.data["payment_account"][0]
    response = p["client"].patch(tenant_url, {"payment_account": "abc"}, format="json")
    assert response.status_code == 400
    response = p["client"].patch(tenant_url, {"payment_account": ""}, format="json")
    assert response.status_code == 200 and response.data["payment_account"] == ""


# Rules -----------------------------------------------------------------------------------------


def test_payment_without_vs_from_the_tenants_account(pilot):
    p = pilot
    Tenant.objects.filter(pk=p["tenant"].pk).update(payment_account="0000002000145399/0300")
    tx = ingest(p, vs="")
    assert tx.status == "matched" and tx.auto and tx.payment.lease == p["lease"]
    assert "podle účtu plátce" in tx.reason


def test_vs_wins_over_the_account_of_another_lease(pilot):
    p = pilot
    other_tenant = Tenant.objects.create(organization=p["org"], name="Petr Malý", email="p@x.test")
    parking = second_lease(p, tenant=other_tenant)
    Tenant.objects.filter(pk=other_tenant.pk).update(payment_account=PAYER)
    tx = ingest(p)  # VS 2026002 = Jana's flat, from Petr's account.
    assert tx.status == "matched" and tx.payment.lease == p["lease"]
    assert f"dřív platilo za {services.lease_label(parking)}" in tx.reason


def test_several_leases_exact_debt_wins(pilot):
    p = pilot
    parking = second_lease(p)
    Tenant.objects.filter(pk=p["tenant"].pk).update(payment_account=PAYER)
    charge(p["lease"], dt.date(2026, 10, 15), 28_000_00)  # Older, but not the amount.
    charge(parking, dt.date(2026, 11, 15), 1_500_00)
    tx = ingest(p, vs="", amount="1 500,00")
    assert tx.status == "matched" and tx.payment.lease == parking
    assert "přesně odpovídá dluhu" in tx.reason


def test_several_leases_oldest_debt_takes_the_whole_payment(pilot):
    p = pilot
    parking = second_lease(p)
    Tenant.objects.filter(pk=p["tenant"].pk).update(payment_account=PAYER)
    charge(p["lease"], dt.date(2026, 11, 15), 28_000_00)
    charge(parking, dt.date(2026, 10, 15), 1_500_00)
    tx = ingest(p, vs="", amount="40 000,00")  # More than any debt: all to one lease.
    assert tx.status == "matched" and tx.payment.lease == parking
    assert tx.payment.amount == 40_000_00 and "nejstarší nezaplacený" in tx.reason


def test_several_leases_without_debt_wait(pilot):
    p = pilot
    second_lease(p)
    Tenant.objects.filter(pk=p["tenant"].pk).update(payment_account=PAYER)
    charge(p["lease"], dt.date(2027, 1, 15), 28_000_00)  # Not due yet: no debt today.
    tx = ingest(p, vs="")
    assert tx.status == "review" and "podle dluhu nejde vybrat" in tx.reason


def test_learned_account_covers_the_tenants_other_leases(pilot):
    """An account seen on a payment belongs to the tenant, not only to that lease."""
    p = pilot
    parking = second_lease(p)
    Payment.objects.create(
        organization=p["org"],
        lease=p["lease"],
        received_on=dt.date(2026, 11, 5),
        amount=28_000_00,
        counter_account=PAYER,
    )
    charge(parking, dt.date(2026, 11, 15), 1_500_00)
    tx = ingest(p, vs="", amount="1 500,00")
    assert tx.status == "matched" and tx.payment.lease == parking


def test_unverified_notice_never_credits_even_with_known_vs(pilot):
    tx = ingest(pilot, sign=False)
    assert tx.status == "review" and not Payment.objects.exists()


# Undo -------------------------------------------------------------------------------------------


def test_unmatch_returns_to_queue_and_can_go_to_another_lease(pilot):
    p = pilot
    parking = second_lease(p)
    tx = ingest(p)
    paid = url(p, f"leases/{p['lease'].pk}/")
    response = p["client"].post(url(p, f"bank/transactions/{tx.pk}/unmatch/"))
    assert response.status_code == 200 and response.data["status"] == "review"
    assert response.data["auto"] is False and "je zrušené" in response.data["reason"]
    old = Payment.objects.get()
    assert old.cancelled_at and old.cancelled_by == p["user"]
    assert p["client"].get(url(p, "bank/transactions/?open=1")).data[0]["id"] == str(tx.pk)
    again = p["client"].post(url(p, f"bank/transactions/{tx.pk}/unmatch/"))
    assert again.status_code == 409
    response = p["client"].post(
        url(p, f"bank/transactions/{tx.pk}/confirm/"), {"lease": parking.pk}, format="json"
    )
    assert response.status_code == 200 and response.data["lease"]["id"] == parking.pk
    live = Payment.objects.filter(cancelled_at__isnull=True)
    assert [x.lease for x in live] == [parking]
    assert p["client"].get(paid).status_code == 200


def test_cancelling_the_payment_on_the_lease_returns_the_notice_to_the_queue(pilot):
    p = pilot
    tx = ingest(p)
    response = p["client"].post(
        url(p, f"payments/{tx.payment.pk}/cancel/"), {"reason": "Omyl"}, format="json"
    )
    assert response.status_code == 200
    tx.refresh_from_db()
    assert tx.status == "review" and tx.payment is None and tx.reason.endswith("Omyl")


# Repeating and concurrency --------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_concurrent_ingest_of_one_notice_creates_one_payment(pilot):
    p = pilot
    raw = notice(p["org"].inbound_address)
    errors = []

    def run():
        try:
            services.ingest(raw)
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert BankTransaction.objects.count() == 1 and Payment.objects.count() == 1
