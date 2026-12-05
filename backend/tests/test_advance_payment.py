"""Rent paid a month ahead: January is due on the due day in December, issued on 1 December."""

import datetime as dt

import pytest
from django.core.management import call_command

from leasing.models import ChargeRule, Lease
from ledger.models import Charge, Payment
from ledger.overview import month_totals, overview
from ledger.services import generate_charges, generate_due, lease_balance

KC = 100
D = dt.date


@pytest.fixture
def advance(pilot):
    """The pilot flat let from September 2026, paid in advance by the 15th."""
    lease = pilot["lease"]
    Lease.objects.filter(pk=lease.pk).update(pays_in_advance=True, start_date=D(2026, 9, 1))
    ChargeRule.objects.filter(lease=lease).update(valid_from=D(2026, 9, 1))
    lease.refresh_from_db()
    return {**pilot, "lease": lease}


def test_due_dates(advance):
    lease = advance["lease"]
    assert lease.charge_due_date(D(2026, 9, 1)) == D(2026, 9, 1)  # First month: on the start.
    assert lease.charge_due_date(D(2026, 10, 1)) == D(2026, 9, 15)
    assert lease.charge_due_date(D(2027, 1, 1)) == D(2026, 12, 15)
    lease.start_date = D(2026, 9, 20)  # Started after the due day: October is due on the start.
    assert lease.charge_due_date(D(2026, 10, 1)) == D(2026, 9, 20)
    lease.pays_in_advance = False
    assert lease.charge_due_date(D(2027, 1, 1)) == D(2027, 1, 15)


def test_first_of_month_issues_next_month(advance):
    lease = advance["lease"]
    for month in (9, 10, 11):
        generate_charges(lease, D(2026, month, 1))
    assert generate_due(None, D(2026, 12, 1)) == 4  # December and January, 2 items each.
    assert generate_due(None, D(2026, 12, 2)) == 0  # Repeating is safe.
    january = Charge.objects.filter(lease=lease, period=D(2027, 1, 1))
    assert {c.due_date for c in january} == {D(2026, 12, 15)}

    # A lease ending in December gets no January.
    Lease.objects.filter(pk=lease.pk).update(end_date=D(2026, 12, 31))
    lease.refresh_from_db()
    assert lease.periods_to_issue(D(2026, 12, 1)) == [D(2026, 12, 1)]


def test_overdue_and_balance_follow_advance_due_dates(advance):
    p = advance
    lease = p["lease"]
    for month in (9, 10, 11, 12):
        generate_charges(lease, D(2026, month, 1))
    generate_charges(lease, D(2027, 1, 1))
    # September to December paid; January (due 15 December) not yet.
    Payment.objects.create(
        organization=p["org"], lease=lease, received_on=D(2026, 11, 14), amount=4 * 28_000 * KC
    )
    before = lease_balance(lease, today=D(2026, 12, 15))
    assert (before["overdue"], before["next_due"]["date"]) == (0, D(2026, 12, 15))
    after = lease_balance(lease, as_of=D(2026, 12, 16))
    assert (after["charged"], after["overdue"]) == (5 * 28_000 * KC, 28_000 * KC)
    assert after["history"][0]["period"] == D(2027, 1, 1)
    assert after["history"][0]["status"] == "overdue"


def test_overview_expects_next_month_and_flags_missing_issue(advance):
    p = advance
    lease = p["lease"]
    for month in (9, 10, 11, 12):
        generate_charges(lease, D(2026, month, 1))

    # December cash: the January rent is due on 15 December, not yet issued → planned.
    december = month_totals(p["org"].pk, D(2026, 12, 1))
    assert (december["expected"], december["planned"]) == (28_000 * KC, 28_000 * KC)
    # November expected the December rent (due 15 November).
    assert month_totals(p["org"].pk, D(2026, 11, 1))["expected"] == 28_000 * KC

    items = overview(p["org"].pk, D(2026, 12, 1), D(2026, 12, 5))["worklist"]
    missing = [i for i in items if i["kind"] == "no_charges"]
    assert [(i["property_name"], i["date"]) for i in missing] == [("Byt 2B", D(2027, 1, 1))]

    call_command("generate_charges")  # Without --period: what should exist by today.
    generate_due(None, D(2026, 12, 5))
    december = month_totals(p["org"].pk, D(2026, 12, 1))
    assert (december["expected"], december["planned"]) == (28_000 * KC, 0)
    items = overview(p["org"].pk, D(2026, 12, 1), D(2026, 12, 5))["worklist"]
    assert not [i for i in items if i["kind"] == "no_charges"]


def test_lease_api_exposes_payment_timing(advance):
    p = advance
    url = f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/"
    assert p["client"].get(url).data["pays_in_advance"] is True
    response = p["client"].patch(url, {"pays_in_advance": False}, format="json")
    assert response.status_code == 200 and response.data["pays_in_advance"] is False
