"""A user of one organization never sees another organization's data, even by direct ID."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from organizations.models import Membership, Organization

from .conftest import lease_url


@pytest.fixture
def outsider(db):
    org = Organization.objects.create(name="Druhá správa")
    user = get_user_model().objects.create_user("spravce@druha.test", password="x")
    Membership.objects.create(user=user, organization=org, role=Membership.Role.OWNER)
    client = APIClient()
    client.force_authenticate(user)
    return {"org": org, "client": client}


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
        {"unit": pilot["lease"].unit_id, "tenant_names": "X", "start_date": "2026-01-01"},
    )
    assert response.status_code == 400


def test_anonymous_is_rejected(pilot):
    assert APIClient().get(lease_url(pilot, "charges/balance/")).status_code == 403
