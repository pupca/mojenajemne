"""Administrace → Uživatelé (#92): password link, deactivation and the superadmin role."""

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client
from rest_framework.test import APIClient

from administration.models import AuditEntry

USERS = "/api/admin/users/"
PASSWORD = "Dlouhe-heslo-2026"


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return {"user": user, "client": client}


def manager(pilot):
    user = pilot["user"]
    user.email = "spravce@pilot.test"
    user.set_password(PASSWORD)
    user.save()
    return user


def sign_in(user) -> Client:
    client = Client()
    response = client.post(
        "/api/auth/login/",
        {"username": user.username, "password": PASSWORD},
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    return client


def actions():
    return list(AuditEntry.objects.order_by("created_at").values_list("action", flat=True))


def test_only_a_superadmin_acts_on_users(pilot, outsider, admin):
    target = manager(pilot)
    for client in (pilot["client"], outsider["client"]):
        for path in ("password-link", "deactivate", "activate", "superadmin"):
            response = client.post(f"{USERS}{target.pk}/{path}/", {"grant": True}, format="json")
            assert response.status_code == 404
    target.refresh_from_db()
    assert target.is_active and not target.is_superuser and actions() == []


def test_password_link_is_e_mailed_and_never_shown(pilot, admin):
    target = manager(pilot)
    mail.outbox.clear()
    response = admin["client"].post(f"{USERS}{target.pk}/password-link/")
    assert response.status_code == 200
    assert response.data["email"] == "spravce@pilot.test" and response.data["password"] is True
    message = mail.outbox[-1]
    assert message.to == ["spravce@pilot.test"] and "provozovatel" in message.body
    assert "/heslo/" in message.body
    assert actions() == ["send_password_link"]


def test_deactivation_ends_sessions_and_blocks_sign_in_until_activated(pilot, admin):
    target = manager(pilot)
    session = sign_in(target)
    assert session.get("/api/auth/me/").status_code == 200

    response = admin["client"].post(f"{USERS}{target.pk}/deactivate/")
    assert response.status_code == 200 and response.data["is_active"] is False
    assert session.get("/api/auth/me/").status_code == 403  # The open session no longer works.
    assert session.get(f"/api/orgs/{pilot['org'].pk}/properties/").status_code == 403
    refused = Client().post(
        "/api/auth/login/",
        {"username": target.username, "password": PASSWORD},
        content_type="application/json",
    )
    assert refused.status_code == 400
    # No password link to a deactivated account.
    assert admin["client"].post(f"{USERS}{target.pk}/password-link/").status_code == 409

    response = admin["client"].post(f"{USERS}{target.pk}/activate/")
    assert response.status_code == 200 and response.data["is_active"] is True
    sign_in(target)
    assert actions() == ["deactivate_user", "activate_user"]


def test_superadmin_role_granted_and_revoked_never_for_oneself(pilot, admin):
    target = manager(pilot)
    url = f"{USERS}{target.pk}/superadmin/"
    granted = admin["client"].post(url, {"grant": True}, format="json")
    assert granted.status_code == 200 and granted.data["is_superuser"] is True
    assert sign_in(target).get("/api/admin/users/").status_code == 200
    # A superadmin is not deactivated before the role goes.
    assert admin["client"].post(f"{USERS}{target.pk}/deactivate/").status_code == 409
    revoked = admin["client"].post(url, {"grant": False}, format="json")
    assert revoked.status_code == 200 and revoked.data["is_superuser"] is False
    assert sign_in(target).get("/api/admin/users/").status_code == 404
    assert admin["client"].post(url, {"grant": "ano"}, format="json").status_code == 400

    me = admin["user"].pk
    own = admin["client"].post(f"{USERS}{me}/superadmin/", {"grant": False}, format="json")
    assert own.status_code == 409
    assert admin["client"].post(f"{USERS}{me}/deactivate/").status_code == 409
    admin["user"].refresh_from_db()
    assert admin["user"].is_superuser and admin["user"].is_active
    assert actions() == ["grant_superadmin", "revoke_superadmin"]
    assert AuditEntry.objects.filter(actor=admin["user"]).count() == 2


def test_list_marks_the_superadmin_themself(admin):
    rows = admin["client"].get(USERS, {"q": "root@platform.test"}).data["results"]
    assert [(r["email"], r["is_me"]) for r in rows] == [("root@platform.test", True)]
