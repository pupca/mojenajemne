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


def test_months_carry_their_charges_and_payments(pilot):
    p = pilot
    charge(p, dt.date(2026, 10, 15))  # Period November.
    charge(p, dt.date(2026, 11, 15))  # Period December.
    pay(p, dt.date(2026, 9, 20), 28_000_00)  # Ahead of time: a month without a charge.
    pay(p, dt.date(2026, 11, 10), 10_000_00)
    pay(
        p, dt.date(2026, 11, 12), 5_000_00, cancelled_at=timezone.now(), cancel_reason="Omyl"
    )  # Not counted.

    data = tenant(p).get(f"/api/portal/leases/{p['lease'].pk}/history/").json()
    months = {row["period"]: row for row in data["results"]}
    assert list(months) == ["2026-12-01", "2026-11-01", "2026-09-01"]

    december, november, september = months.values()
    assert (december["charged"], december["paid"], december["payments"]) == (
        28_000_00,
        10_000_00,
        [],
    )
    assert [i["label"] for i in december["items"]] == ["Nájemné"]
    # The November payment shows in November, the month it arrived.
    assert [pm["amount"] for pm in november["payments"]] == [10_000_00]
    assert november["paid"] == 28_000_00 and november["status"] == "paid"
    assert september["status"] is None and september["items"] == []
    assert [pm["received_on"] for pm in september["payments"]] == ["2026-09-20"]


def test_another_tenant_gets_nothing(pilot, outsider):
    stranger = get_user_model().objects.create_user("cizi@example.test", "cizi@example.test")
    client = Client()
    client.force_login(stranger)
    assert client.get(f"/api/portal/leases/{pilot['lease'].pk}/history/").status_code == 404
