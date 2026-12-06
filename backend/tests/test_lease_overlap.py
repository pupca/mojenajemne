"""One property, one lease at a time; a future lease shows on the property (#46)."""

import datetime as dt

from leasing.models import Lease


def leases_url(p):
    return f"/api/orgs/{p['org'].pk}/leases/"


def create(p, prop, start, end=None):
    body = {"property": prop.pk, "tenant": p["tenant"].pk, "start_date": start}
    if end:
        body["end_date"] = end
    return p["client"].post(leases_url(p), body, format="json")


def test_a_second_lease_on_the_same_dates_is_refused(pilot):
    p = pilot
    assert create(p, p["parking"], "2027-01-01").status_code == 201
    twice = create(p, p["parking"], "2027-01-01")  # The double lease from the bug report.
    assert twice.status_code == 400
    assert "Stání G12 je v tu dobu pronajaté: Jana Nováková od 1. 1. 2027" in str(
        twice.data["start_date"]
    )
    # The flat is rented from 1. 6. 2026 with no end: a lease later on still clashes.
    assert create(p, p["lease"].property, "2028-03-01").status_code == 400


def test_leases_one_after_another_are_fine(pilot):
    p = pilot
    assert create(p, p["parking"], "2027-01-01", "2027-06-30").status_code == 201
    assert create(p, p["parking"], "2027-07-01").status_code == 201
    # An ended lease does not block, and editing a lease does not clash with itself.
    Lease.objects.filter(pk=p["lease"].pk).update(
        status=Lease.Status.ENDED, end_date=dt.date(2026, 11, 30)
    )
    assert create(p, p["lease"].property, "2026-12-01").status_code == 201
    first = Lease.objects.get(property=p["parking"], start_date=dt.date(2027, 1, 1))
    moved = p["client"].patch(
        f"{leases_url(p)}{first.pk}/", {"end_date": "2027-07-15"}, format="json"
    )
    assert moved.status_code == 400  # Now it would run into the July lease.
    ok = p["client"].patch(f"{leases_url(p)}{first.pk}/", {"end_date": "2027-05-31"}, format="json")
    assert ok.status_code == 200, ok.data


def test_a_property_shows_its_future_lease(pilot):
    p = pilot
    create(p, p["parking"], "2030-01-01")
    lease = Lease.objects.get(property=p["parking"])
    url = f"/api/orgs/{p['org'].pk}/properties/"
    parking = next(x for x in p["client"].get(url).data if str(x["id"]) == str(p["parking"].pk))
    assert parking["upcoming_lease"] is None  # A draft promises nothing yet.
    Lease.objects.filter(pk=lease.pk).update(status=Lease.Status.ACTIVE)
    parking = next(x for x in p["client"].get(url).data if str(x["id"]) == str(p["parking"].pk))
    assert parking["occupancy"] == "vacant"
    assert parking["upcoming_lease"]["start_date"] == dt.date(2030, 1, 1)
    assert parking["upcoming_lease"]["tenant"]["name"] == "Jana Nováková"
