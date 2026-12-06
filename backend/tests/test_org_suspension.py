"""Pozastavená organizace (#91): nobody reaches it, its jobs skip it, its data stays."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from rest_framework.test import APIClient

from administration.models import AuditEntry
from banking import services as bank
from leasing.models import Lease, Property, Tenant
from ledger import services as ledger
from ledger.models import Charge
from notifications import services as notify
from organizations.models import Membership, Organization

PASSWORD = "Dlouhe-heslo-2026"


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return {"user": user, "client": client}


def suspend(admin, org, reason="Neplatí"):
    return admin["client"].post(
        f"/api/admin/organizations/{org.pk}/suspend/", {"reason": reason}, format="json"
    )


def login(email):
    return Client().post(
        "/api/auth/login/",
        {"username": email, "password": PASSWORD},
        content_type="application/json",
    )


def with_password(user):
    user.set_password(PASSWORD)
    user.save()
    return user


def tenant_user(p):
    jana = with_password(
        get_user_model().objects.create_user("jana@example.test", "jana@example.test")
    )
    Tenant.objects.filter(pk=p["tenant"].pk).update(user=jana)
    return jana


def test_suspended_organization_is_unreachable_until_resumed(pilot, admin):
    manager = with_password(pilot["user"])
    jana = tenant_user(pilot)
    org_url = f"/api/orgs/{pilot['org'].pk}/properties/"
    assert pilot["client"].get(org_url).status_code == 200

    assert suspend(admin, pilot["org"], " ").status_code == 400
    response = suspend(admin, pilot["org"])
    assert response.status_code == 200 and response.data["suspended_reason"] == "Neplatí"

    # Sign-in refused with an explanation, for the manager and for the tenant.
    for user in (manager, jana):
        refused = login(user.email or user.username)
        assert refused.status_code == 403
        assert "pozastavená" in refused.json()["detail"]
    # A session from before: the API answers 404 and /me ends the session.
    assert pilot["client"].get(org_url).status_code == 404
    session = Client()
    session.force_login(jana)
    assert session.get("/api/portal/leases/").json() == []
    me = session.get("/api/auth/me/")
    assert me.status_code == 403 and "pozastavená" in me.json()["detail"]
    assert session.get("/api/auth/me/").status_code in (401, 403)  # Logged out.
    # Data stays.
    assert Lease.objects.filter(organization=pilot["org"]).count() == 1

    resumed = admin["client"].post(f"/api/admin/organizations/{pilot['org'].pk}/resume/")
    assert resumed.status_code == 200 and resumed.data["suspended_at"] is None
    assert login(manager.username).status_code == 200
    assert login(jana.email).status_code == 200
    assert pilot["client"].get(org_url).status_code == 200
    entries = AuditEntry.objects.order_by("created_at")
    assert [(e.action, e.organization_id) for e in entries] == [
        ("suspend_organization", pilot["org"].pk),
        ("resume_organization", pilot["org"].pk),
    ]
    assert entries[0].detail == "Neplatí" and "Neplatí" in entries[1].detail


def test_access_elsewhere_still_signs_in_without_the_suspended_one(pilot, outsider, admin):
    manager = with_password(pilot["user"])
    Membership.objects.create(user=manager, organization=outsider["org"])
    jana = tenant_user(pilot)
    other = Tenant.objects.create(organization=outsider["org"], name="Jana", user=jana)
    flat = Property.objects.create(organization=outsider["org"], name="Byt 5", address="Jinde")
    Lease.objects.create(
        organization=outsider["org"],
        property=flat,
        tenant=other,
        start_date=dt.date(2026, 6, 1),
        status=Lease.Status.ACTIVE,
    )
    suspend(admin, pilot["org"])

    signed_in = login(manager.username)
    assert signed_in.status_code == 200
    assert [o["name"] for o in signed_in.json()["organizations"]] == ["Druhá správa"]
    client = Client()
    assert client.post(
        "/api/auth/login/",
        {"username": jana.email, "password": PASSWORD},
        content_type="application/json",
    ).json()["portal"]
    leases = client.get("/api/portal/leases/").json()
    assert [lease["property_name"] for lease in leases] == ["Byt 5"]
    # Superadmins are never locked out.
    assert admin["client"].get("/api/auth/me/").status_code == 200


def test_switching_to_a_locked_out_user_is_refused(pilot, admin):
    suspend(admin, pilot["org"])
    response = admin["client"].post(f"/api/admin/users/{pilot['user'].pk}/impersonate/")
    assert response.status_code == 409 and "pozastavené" in response.data["detail"]


def test_jobs_skip_a_suspended_organization(pilot, admin):
    Organization.objects.filter(pk=pilot["org"].pk).update(reminders_enabled=True)
    suspend(admin, pilot["org"])
    today = dt.date(2026, 7, 1)
    assert ledger.generate_due(None, today) == 0
    assert ledger.generate_for_organization(None, dt.date(2026, 7, 1)) == 0
    assert not Charge.objects.filter(lease=pilot["lease"]).exists()
    assert notify.run_all(today) == 0

    admin["client"].post(f"/api/admin/organizations/{pilot['org'].pk}/resume/")
    assert ledger.generate_due(None, today) > 0


def test_bank_notice_for_a_suspended_organization_is_refused(pilot, admin):
    suspend(admin, pilot["org"])
    with pytest.raises(bank.BankError, match="pozastavená"):
        bank.ingest(b"Subject: x\n\nx", Organization.objects.get(pk=pilot["org"].pk))


def test_only_a_superadmin_suspends(pilot, outsider):
    url = f"/api/admin/organizations/{pilot['org'].pk}/suspend/"
    for client in (pilot["client"], outsider["client"]):
        assert client.post(url, {"reason": "x"}, format="json").status_code == 404
    assert Organization.objects.get(pk=pilot["org"].pk).suspended_at is None
