"""Přihlásit se jako (#88): the superadmin continues as a manager or tenant, with limits."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from administration.models import AuditEntry
from leasing.models import Tenant

from .test_signing import doc_url, portal_doc, request, upload

LAST_LOGIN = dt.datetime(2026, 11, 1, 9, 0, tzinfo=dt.UTC)


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.APP_BASE_URL = "http://app.test"


@pytest.fixture
def root(db):
    """A superadmin logged in with a real session (impersonation replaces the session)."""
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = Client()
    client.force_login(user)
    return {"user": user, "client": client}


def switch(root, user):
    return root["client"].post(f"/api/admin/users/{user.pk}/impersonate/")


def jana_account(p):
    jana = get_user_model().objects.create_user(
        "jana@example.test", "jana@example.test", last_login=LAST_LOGIN
    )
    Tenant.objects.filter(pk=p["tenant"].pk).update(user=jana, email="jana@example.test")
    return jana


def test_switch_to_a_manager(pilot, root):
    p = pilot
    p["user"].email = "spravce@pilot.test"
    p["user"].save()
    response = switch(root, p["user"])
    assert response.status_code == 200
    assert response.json()["email"] == "spravce@pilot.test"
    me = root["client"].get("/api/auth/me/").json()
    assert me["id"] == p["user"].pk and me["impersonated_by"] == "root@platform.test"
    assert me["organizations"][0]["role"] == "owner" and me["is_superuser"] is False
    # Now the manager: the organization's data, no administration.
    assert root["client"].get(f"/api/orgs/{p['org'].pk}/tenants/").status_code == 200
    assert root["client"].get("/api/admin/users/").status_code == 404

    entry = AuditEntry.objects.get()
    assert entry.action == "impersonate"
    assert (entry.actor, entry.target_user) == (root["user"], p["user"])
    assert entry.ip == "127.0.0.1"
    # Back only by logging out: the session is the manager's, then nobody's.
    assert root["client"].post("/api/auth/logout/").status_code == 204
    assert root["client"].get("/api/auth/me/").status_code in (401, 403)


def test_switch_to_a_tenant_keeps_their_last_login(pilot, root):
    jana = jana_account(pilot)
    assert switch(root, jana).status_code == 200
    portal = root["client"].get("/api/portal/leases/").json()
    assert [lease["id"] for lease in portal] == [str(pilot["lease"].pk)]
    jana.refresh_from_db()
    assert jana.last_login == LAST_LOGIN  # The switch is not her own sign-in.


def test_who_cannot_be_switched_to(pilot, root, outsider):
    other = get_user_model().objects.create_superuser("root2@platform.test", "root2@platform.test")
    response = switch(root, other)
    assert response.status_code == 409 and "superadmina" in response.json()["detail"]
    assert switch(root, root["user"]).status_code == 409
    pilot["user"].is_active = False
    pilot["user"].save()
    assert switch(root, pilot["user"]).status_code == 409
    assert root["client"].post("/api/admin/users/999999/impersonate/").status_code == 404
    assert not AuditEntry.objects.exists()
    # Nobody but a superadmin can switch (404, as if the endpoint did not exist).
    jana = jana_account(pilot)
    manager = Client()
    manager.force_login(get_user_model().objects.get(username="spravce@druha.test"))
    assert manager.post(f"/api/admin/users/{jana.pk}/impersonate/").status_code == 404
    assert manager.get("/api/auth/me/").json()["impersonated_by"] is None


def test_no_signing_and_no_password_after_switching(
    pilot, root, django_capture_on_commit_callbacks
):
    p = pilot
    jana = jana_account(p)
    Tenant.objects.filter(pk=p["tenant"].pk).update(email="jana@example.test")
    document = upload(p, kind="contract").data
    request(p, document, django_capture_on_commit_callbacks)

    # As the manager: neither signing as the landlord nor signing right when asking.
    switch(root, p["user"])
    client = root["client"]
    signed = client.post(doc_url(p, document, "signature/sign/"))
    assert signed.status_code == 403 and "administraci" in signed.json()["detail"]
    other = upload(p, name="dodatek.pdf", kind="amendment").data
    at_once = client.post(
        doc_url(p, other, "signature/"), {"sign_now": True}, content_type="application/json"
    )
    assert at_once.status_code == 403

    # As the tenant: neither signing nor declining in the portal.
    client.post("/api/auth/logout/")
    client.force_login(root["user"])
    switch(root, jana)
    sign = client.post(
        portal_doc(p, document, "sign/"), {"agree": True}, content_type="application/json"
    )
    assert sign.status_code == 403
    decline = client.post(
        portal_doc(p, document, "decline/"), {"reason": "Ne"}, content_type="application/json"
    )
    assert decline.status_code == 403
    reset = client.post(
        "/api/auth/password/reset/", {"email": "jana@example.test"}, content_type="application/json"
    )
    assert reset.status_code == 403
    assert client.post("/api/auth/password/set/", {}).status_code == 403
    assert AuditEntry.objects.filter(action="impersonate").count() == 2
