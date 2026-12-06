"""A user of one organization never sees another organization's data, even by direct ID."""

from rest_framework.test import APIClient

from .conftest import lease_url


def test_other_org_gets_nothing_by_direct_id(pilot, outsider):
    pilot["client"].post(lease_url(pilot, "charges/generate/"), {"period": "2026-12"})
    c = outsider["client"]
    for suffix in ["", "charges/", "charges/balance/", "amendments/", "deposits/", "rules/"]:
        assert c.get(lease_url(pilot, suffix)).status_code == 404, suffix
    assert c.get(f"/api/orgs/{pilot['org'].pk}/leases/").status_code == 404
    assert c.get(f"/api/orgs/{pilot['org'].pk}/payments/").status_code == 404
    # Own org URL with the pilot lease ID.
    other = f"/api/orgs/{outsider['org'].pk}/leases/{pilot['lease'].pk}/"
    assert c.get(other).status_code == 404
    assert c.get(other + "charges/balance/").status_code == 404


def test_cannot_attach_foreign_objects(pilot, outsider):
    c = outsider["client"]
    response = c.post(
        f"/api/orgs/{outsider['org'].pk}/payments/",
        {"lease": pilot["lease"].pk, "received_on": "2026-12-10", "amount": 100},
    )
    assert response.status_code == 400
    response = c.post(
        f"/api/orgs/{outsider['org'].pk}/leases/",
        {
            "property": pilot["lease"].property_id,
            "new_tenant": {"name": "X", "email": "x@example.test", "phone": "1"},
            "start_date": "2026-01-01",
        },
        format="json",
    )
    assert response.status_code == 400


def test_anonymous_is_rejected(pilot):
    assert APIClient().get(lease_url(pilot, "charges/balance/")).status_code == 403
