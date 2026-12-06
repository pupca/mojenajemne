"""Portal history per month with the payments received in it (#103)."""

import datetime as dt

from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone

from core.dates import add_months, month_start
from leasing.models import Tenant
from ledger.models import Charge, Payment


def tenant(p) -> Client:
    user = get_user_model().objects.create_user("jana@example.test", "jana@example.test")
    Tenant.objects.filter(pk=p["tenant"].pk).update(user=user)
    client = Client()
    client.force_login(user)
    return client


def charge(p, due, amount=28_000_00, label="Nájemné"):
    return Charge.objects.create(
        organization=p["org"],
        lease=p["lease"],
        kind=Charge.Kind.RENT,
        label=label,
        period=add_months(month_start(due), 1),
        due_date=due,
        amount=amount,
    )


def pay(p, day, amount, **extra):
    return Payment.objects.create(
        organization=p["org"], lease=p["lease"], received_on=day, amount=amount, **extra
    )


def test_payments_show_under_the_months_they_paid(pilot):
    p = pilot
    charge(p, dt.date(2026, 9, 15))  # Period October.
    charge(p, dt.date(2026, 10, 15))  # Period November.
    charge(p, dt.date(2026, 11, 15))  # Period December.
    pay(p, dt.date(2026, 9, 12), 18_000_00)  # October in two parts.
    pay(p, dt.date(2026, 9, 24), 10_000_00)
    pay(p, dt.date(2026, 11, 5), 28_000_00)  # November, late.
    pay(
        p, dt.date(2026, 11, 12), 5_000_00, cancelled_at=timezone.now(), cancel_reason="Omyl"
    )  # Not counted.
    pay(p, dt.date(2026, 11, 13), 30_000_00)  # December, and 2 000 more.

    data = tenant(p).get(f"/api/portal/leases/{p['lease'].pk}/history/").json()
    months = {row["period"]: row for row in data["results"]}
    assert list(months) == ["2026-12-01", "2026-11-01", "2026-10-01"]

    def shown(month):
        return [(pm["received_on"], pm["amount"], pm["total"]) for pm in month["payments"]]

    december, november, october = months.values()
    assert shown(october) == [
        ("2026-09-24", 10_000_00, 10_000_00),
        ("2026-09-12", 18_000_00, 18_000_00),
    ]
    assert shown(november) == [("2026-11-05", 28_000_00, 28_000_00)]
    # December's rent paid in November sits under December, the overpayment with it.
    assert shown(december) == [
        ("2026-11-13", 2_000_00, 30_000_00),
        ("2026-11-13", 28_000_00, 30_000_00),
    ]
    assert [i["label"] for i in december["items"]] == ["Nájemné"]


def test_a_payment_covering_two_months_shows_under_both(pilot):
    p = pilot
    charge(p, dt.date(2026, 10, 15))
    charge(p, dt.date(2026, 11, 15))
    pay(p, dt.date(2026, 10, 10), 40_000_00)

    data = tenant(p).get(f"/api/portal/leases/{p['lease'].pk}/history/").json()
    december, november = data["results"]
    assert [pm["amount"] for pm in november["payments"]] == [28_000_00]
    assert [pm["amount"] for pm in december["payments"]] == [12_000_00]
    assert december["paid"] == 12_000_00


def test_payments_without_charges_get_their_own_months(pilot):
    p = pilot
    pay(p, dt.date(2026, 9, 20), 3_000_00)
    pay(p, dt.date(2026, 8, 2), 2_000_00)

    data = tenant(p).get(f"/api/portal/leases/{p['lease'].pk}/history/").json()
    assert [(r["period"], r["status"], len(r["payments"])) for r in data["results"]] == [
        ("2026-09-01", None, 1),
        ("2026-08-01", None, 1),
    ]


def test_another_tenant_gets_nothing(pilot, outsider):
    stranger = get_user_model().objects.create_user("cizi@example.test", "cizi@example.test")
    client = Client()
    client.force_login(stranger)
    assert client.get(f"/api/portal/leases/{pilot['lease'].pk}/history/").status_code == 404
