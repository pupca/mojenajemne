"""Platform administration (#96): superadmin only, organizations, users and the audit."""

import pytest
from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from administration.models import AuditEntry
from leasing.models import Lease, Property

ENDPOINTS = ["/api/admin/organizations/", "/api/admin/users/", "/api/admin/audit/"]


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return {"user": user, "client": client}


def test_only_a_superadmin_sees_the_section(pilot, outsider, admin):
    for url in ENDPOINTS:
        assert pilot["client"].get(url).status_code == 404  # An organization owner.
        assert outsider["client"].get(url).status_code == 404
        assert APIClient().get(url).status_code in (403, 404)  # Anonymous: never the data.
        assert admin["client"].get(url).status_code == 200
    # Staff (the former Django admin flag) is not a superadmin, nor a deactivated superadmin.
    staff = get_user_model().objects.create_user(
        "staff@platform.test", "staff@platform.test", is_staff=True
    )
    client = APIClient()
    client.force_authenticate(staff)
    assert client.get(ENDPOINTS[0]).status_code == 404
    admin["user"].is_active = False
    admin["user"].save()
    assert admin["client"].get(ENDPOINTS[0]).status_code == 404


def test_me_says_who_is_a_superadmin(pilot, admin):
    assert pilot["client"].get("/api/auth/me/").data["is_superuser"] is False
    me = admin["client"].get("/api/auth/me/").data
    assert me["is_superuser"] is True and me["organizations"] == []


def test_organizations_with_their_size(pilot, outsider, admin):
    Lease.objects.create(
        organization=pilot["org"],
        property=pilot["parking"],
        tenant=pilot["tenant"],
        start_date="2027-01-01",
    )  # A draft does not count.
    Property.objects.create(organization=outsider["org"], name="Dům", address="Nová 1")
    data = {o["name"]: o for o in admin["client"].get(ENDPOINTS[0]).data}
    pilot_org = data["Pilot"]
    assert pilot_org["owners"] == ["spravce@pilot.test"] and pilot_org["members"] == 1
    assert (pilot_org["properties"], pilot_org["leases"], pilot_org["tenants"]) == (2, 1, 1)
    other = data["Druhá správa"]
    assert (other["properties"], other["leases"], other["tenants"]) == (1, 0, 0)


def test_find_managers_and_tenants(pilot, outsider, admin):
    jana = get_user_model().objects.create_user("jana@example.test", "jana@example.test")
    pilot["tenant"].user = jana
    pilot["tenant"].save()
    SocialAccount.objects.create(user=jana, provider="google", uid="123")

    found = admin["client"].get(ENDPOINTS[1], {"q": "nováková"}).data
    assert found["more"] is False and len(found["results"]) == 1
    (row,) = found["results"]
    assert row["email"] == "jana@example.test" and row["name"] == "Jana Nováková"
    assert (row["google"], row["password"], row["organizations"]) == (True, False, [])
    assert row["leases"] == [
        {"id": pilot["lease"].pk, "property": "Byt 2B", "organization": "Pilot"}
    ]

    manager = admin["client"].get(ENDPOINTS[1], {"q": "pilot.test"}).data["results"]
    assert [u["email"] for u in manager] == ["spravce@pilot.test"]
    assert manager[0]["organizations"][0]["role"] == "owner" and manager[0]["password"] is True
    everyone = admin["client"].get(ENDPOINTS[1]).data["results"]
    assert len(everyone) == 4  # Two managers, the tenant and the superadmin.


def test_add_member_grants_superadmin_with_audit(db):
    call_command("add_member", "Root@Platform.test", "--superadmin")
    user = get_user_model().objects.get()
    assert user.is_superuser and not user.memberships.exists()
    entry = AuditEntry.objects.get()
    assert entry.action == "grant_superadmin" and entry.target_email == "root@platform.test"
    assert entry.actor is None  # From the server's command line.
    call_command("add_member", "root@platform.test", "--superadmin")
    assert AuditEntry.objects.count() == 1  # Nothing changed, nothing recorded.

    client = APIClient()
    client.force_authenticate(user)
    (listed,) = client.get("/api/admin/audit/").data
    assert listed["action_label"] == "Udělení superadmina" and listed["actor_email"] == ""


def test_no_django_admin(client, db):
    """#89: the Django admin is gone; /admin belongs to the SPA (Administrace)."""
    from django.conf import settings

    assert "django.contrib.admin" not in settings.INSTALLED_APPS
    assert client.get("/admin/").status_code == 404
