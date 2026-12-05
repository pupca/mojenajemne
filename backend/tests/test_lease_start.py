"""A lease starts as a draft without charges; starting it issues what should already exist."""

import datetime as dt

import pytest
from celery.schedules import crontab
from django.conf import settings
from django.utils import timezone

from core.dates import add_months, month_start
from leasing.models import ChargeRule, Lease
from ledger import services
from ledger.models import Charge

D = dt.date
KC = 100


@pytest.fixture
def draft(pilot):
    """The pilot lease as a draft from 1 December: rent 25 000 + services 3 000, due on the 15th."""
    lease = pilot["lease"]
    lease.status = Lease.Status.DRAFT
    lease.start_date = D(2026, 12, 1)
    lease.save()
    ChargeRule.objects.filter(lease=lease).update(valid_from=lease.start_date)
    return lease


def charges(lease):
    return sorted((c.period, c.due_date, c.amount) for c in Charge.objects.filter(lease=lease))


def test_started_on_6_december_issues_december_and_january(draft):
    preview = services.start_preview(draft, D(2026, 12, 6))
    assert [(m["period"], m["due_date"], m["amount"]) for m in preview] == [
        (D(2026, 12, 1), D(2026, 12, 1), 28_000 * KC),  # the first month: on the start day
        (D(2027, 1, 1), D(2026, 12, 15), 28_000 * KC),  # paid in advance
    ]
    assert not Charge.objects.filter(lease=draft).exists()

    assert services.start_lease(draft, D(2026, 12, 6)) == 4
    draft.refresh_from_db()
    assert draft.status == Lease.Status.ACTIVE
    assert charges(draft) == [
        (D(2026, 12, 1), D(2026, 12, 1), 3_000 * KC),
        (D(2026, 12, 1), D(2026, 12, 1), 25_000 * KC),
        (D(2027, 1, 1), D(2026, 12, 15), 3_000 * KC),
        (D(2027, 1, 1), D(2026, 12, 15), 25_000 * KC),
    ]
    with pytest.raises(services.LedgerError, match="už běží"):
        services.start_lease(draft, D(2026, 12, 6))
    assert services.issue_due(draft, D(2026, 12, 6)) == 0
    assert Charge.objects.filter(lease=draft).count() == 4


def move_start(lease, start):
    Lease.objects.filter(pk=lease.pk).update(start_date=start)
    ChargeRule.objects.filter(lease=lease).update(valid_from=start)
    lease.refresh_from_db()


def test_started_late_issues_the_past_months_too(draft):
    """A lease from 1 October started on 6 December: October to January, unless left out."""
    move_start(draft, D(2026, 10, 1))
    preview = services.start_preview(draft, D(2026, 12, 6))
    assert [(m["period"], m["due_date"], m["past"]) for m in preview] == [
        (D(2026, 10, 1), D(2026, 10, 1), True),  # the first month: on the start day
        (D(2026, 11, 1), D(2026, 10, 15), True),
        (D(2026, 12, 1), D(2026, 11, 15), False),
        (D(2027, 1, 1), D(2026, 12, 15), False),
    ]
    assert services.start_lease(draft, D(2026, 12, 6)) == 8
    assert {c[0] for c in charges(draft)} == {m["period"] for m in preview}


def test_past_months_can_be_left_out(draft):
    """Moved into the app, paid elsewhere until now: only what the daily job would issue."""
    move_start(draft, D(2026, 10, 1))
    assert services.start_lease(draft, D(2026, 12, 6), past=False) == 4
    assert {c[0] for c in charges(draft)} == {D(2026, 12, 1), D(2027, 1, 1)}


def test_lease_starting_later_waits_for_the_month_before(draft):
    move_start(draft, D(2027, 2, 1))
    assert services.start_preview(draft, D(2026, 12, 6)) == []
    assert services.start_lease(draft, D(2026, 12, 6)) == 0
    # The daily job issues February on 1 January (due on the start day, 1 February).
    services.generate_due(None, D(2027, 1, 1))
    assert charges(draft)[-1][:2] == (D(2027, 2, 1), D(2027, 2, 1))


def test_start_through_the_api(pilot, outsider):
    p = pilot
    today = timezone.localdate()
    leases = f"/api/orgs/{p['org'].pk}/leases/"
    created = p["client"].post(
        leases,
        {
            "property": p["parking"].pk,
            "tenants": [p["tenant"].pk],
            "start_date": month_start(today).isoformat(),
            "initial_rules": [{"kind": "rent", "label": "Nájemné", "amount": 1_500 * KC}],
        },
        format="json",
    )
    assert created.status_code == 201 and created.data["status"] == "draft"
    url = f"{leases}{created.data['id']}/"
    assert not Charge.objects.filter(lease_id=created.data["id"]).exists()
    # A draft stays editable; its status changes only by starting it.
    moved = p["client"].patch(url, {"start_date": month_start(today).isoformat()}, format="json")
    assert moved.status_code == 200 and moved.data["locks"]["start"] == ""
    refused = p["client"].patch(url, {"status": "active"}, format="json")
    assert refused.status_code == 400 and "status" in refused.data

    assert outsider["client"].post(f"{url}start/").status_code == 404
    preview = p["client"].get(f"{url}start/").data["months"]
    assert [m["period"] for m in preview] == [month_start(today), add_months(today, 1)]
    started = p["client"].post(f"{url}start/")
    assert started.status_code == 200, started.data
    assert started.data["status"] == "active" and started.data["charges_created"] == 2
    assert started.data["locks"]["start"] and started.data["locks"]["delete"]
    again = p["client"].post(f"{url}start/")
    assert again.status_code == 409 and "už běží" in again.data["detail"]
    assert Charge.objects.filter(lease_id=created.data["id"]).count() == 2


def test_created_as_active_issues_right_away(pilot):
    p = pilot
    today = timezone.localdate()
    created = p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/",
        {
            "property": p["parking"].pk,
            "tenants": [p["tenant"].pk],
            "start_date": month_start(today).isoformat(),
            "status": "active",
            "initial_rules": [{"kind": "rent", "label": "Nájemné", "amount": 1_500 * KC}],
        },
        format="json",
    )
    assert created.status_code == 201
    periods = sorted(
        Charge.objects.filter(lease_id=created.data["id"]).values_list("period", flat=True)
    )
    assert periods == [month_start(today), add_months(month_start(today), 1)]


def test_charges_job_runs_by_the_clock():
    # Not "every 24 h since beat started": beat restarts with every deploy and lost that count.
    schedule = settings.CELERY_BEAT_SCHEDULE["generate-monthly-charges"]["schedule"]
    assert schedule == crontab(minute=5)
