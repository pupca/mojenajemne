"""Google login: only invited users with a verified e-mail get in; nobody signs up."""

from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from django.contrib.auth import get_user_model
from django.test import Client, override_settings

GOOGLE = {
    "google": {
        "SCOPE": ["openid", "email", "profile"],
        "APPS": [{"client_id": "test-client", "secret": "test-secret", "key": ""}],
    }
}


def google_login(client: Client, claims: dict):
    """Runs the whole redirect flow with Google's token endpoint replaced by `claims`."""
    start = client.post("/accounts/google/login/?process=login")
    assert start.status_code == 302
    target = urlparse(start["Location"])
    assert target.netloc == "accounts.google.com"
    state = parse_qs(target.query)["state"][0]
    with (
        mock.patch.object(
            OAuth2Client,
            "get_access_token",
            return_value={"access_token": "t", "id_token": "fake", "expires_in": 3600},
        ),
        mock.patch.object(GoogleOAuth2Adapter, "_decode_id_token", return_value=claims),
    ):
        return client.get("/accounts/google/login/callback/", {"code": "c", "state": state})


def claims(email: str, verified: bool = True, sub: str = "1001") -> dict:
    return {"sub": sub, "email": email, "email_verified": verified, "name": "Správce Testovací"}


@pytest.fixture
def invited(db):
    return get_user_model().objects.create_user(
        "spravce@pilot.test", email="Spravce@Pilot.test", password="x"
    )


@override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE)
def test_invited_user_logs_in_and_gets_linked(invited):
    client = Client()
    response = google_login(client, claims("spravce@pilot.test"))
    assert (response.status_code, response["Location"]) == (302, "/")
    me = client.get("/api/auth/me/").json()
    assert (me["id"], me["is_superuser"]) == (invited.pk, False)
    # No "Successfully signed in" queued for the next Django page (e.g. /admin).
    assert not client.cookies.get("messages") and "_messages" not in client.session
    assert SocialAccount.objects.get(provider="google").user == invited

    # Next time the linked Google account is matched even if the e-mail changed there.
    again = Client()
    response = google_login(again, claims("jiny@pilot.test"))
    assert (response.status_code, response["Location"]) == (302, "/")
    assert again.get("/api/auth/me/").json()["id"] == invited.pk


@override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE)
@pytest.mark.parametrize(
    ("google_claims", "code"),
    [
        (claims("cizi@example.test"), "bez-pozvanky"),
        (claims("spravce@pilot.test", verified=False), "neovereny-email"),
    ],
)
def test_unknown_or_unverified_email_is_refused(invited, google_claims, code):
    client = Client()
    response = google_login(client, google_claims)
    assert (response.status_code, response["Location"]) == (302, f"/?chyba={code}")
    assert client.get("/api/auth/me/").status_code == 403
    assert get_user_model().objects.count() == 1
    assert not SocialAccount.objects.exists()


@override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE)
def test_deactivated_user_cannot_log_in(invited):
    google_login(Client(), claims("spravce@pilot.test"))
    invited.is_active = False
    invited.save()
    client = Client()
    response = google_login(client, claims("spravce@pilot.test"))
    assert response["Location"] == "/?chyba=neaktivni"
    assert client.get("/api/auth/me/").status_code == 403


@override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE)
@pytest.mark.parametrize("linked", [False, True])
def test_suspended_organization_cannot_log_in_with_google(invited, linked):
    """Pozastavená organizace (#91), before and after the Google account is linked."""
    from django.utils import timezone

    from organizations.models import Membership, Organization

    org = Organization.objects.create(name="Pilot", suspended_at=timezone.now())
    Membership.objects.create(user=invited, organization=org)
    if linked:
        SocialAccount.objects.create(user=invited, provider="google", uid="1001")
    client = Client()
    response = google_login(client, claims("spravce@pilot.test"))
    assert response["Location"] == "/?chyba=pozastaveno"
    assert client.get("/api/auth/me/").status_code == 403


@override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE)
def test_login_needs_post_with_csrf(invited):
    client = Client(enforce_csrf_checks=True)
    assert client.get("/accounts/google/login/")["Location"] == "/"
    assert client.post("/accounts/google/login/").status_code == 403


def test_without_google_client_login_returns_with_message(db):
    response = Client().post("/accounts/google/login/")
    assert (response.status_code, response["Location"]) == (302, "/?chyba=google-vypnuto")


def test_csrf_endpoint_reports_google(db, settings):
    settings.GOOGLE_CLIENT_ID = settings.GOOGLE_CLIENT_SECRET = ""
    assert Client().get("/api/auth/csrf/").json()["google"] is False
    settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET = "id", "secret"
    assert Client().get("/api/auth/csrf/").json()["google"] is True


@override_settings(SOCIALACCOUNT_PROVIDERS=GOOGLE)
def test_add_member_then_google_login(db):
    from django.core.management import call_command

    from organizations.models import Membership, Organization

    org = Organization.objects.create(name="Rodina")
    call_command("add_member", "Nova.Spravkyne@Example.test", "--name", "Nová Správkyně")
    call_command("add_member", "nova.spravkyne@example.test", "--role", "owner")
    user = get_user_model().objects.get()
    assert not user.has_usable_password()
    assert Membership.objects.get(user=user, organization=org).role == "owner"

    client = Client()
    google_login(client, claims("nova.spravkyne@example.test"))
    assert client.get("/api/auth/me/").json()["organizations"][0]["name"] == "Rodina"
