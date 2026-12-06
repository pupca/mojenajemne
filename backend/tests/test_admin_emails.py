"""Administrace → E-maily (#93): every sent e-mail across the platform."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from notifications.models import SentEmail

URL = "/api/admin/emails/"


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return client


def email(org, kind, to, status=SentEmail.Status.SENT, error="", days=0):
    sent = SentEmail.objects.create(
        organization=org,
        kind=kind,
        recipients=to,
        subject=f"{kind} pro {to}",
        status=status,
        error=error,
    )
    if days:
        SentEmail.objects.filter(pk=sent.pk).update(
            created_at=timezone.now() - dt.timedelta(days=days)
        )
    return sent


def test_only_a_superadmin_sees_the_emails(pilot, outsider, admin):
    for client in (pilot["client"], outsider["client"]):
        assert client.get(URL).status_code == 404
    assert APIClient().get(URL).status_code in (403, 404)
    assert admin.get(URL).status_code == 200


def test_emails_across_organizations_with_filters(pilot, outsider, admin):
    failed = SentEmail.Status.FAILED
    email(pilot["org"], "reminder", "jana@example.test")
    email(outsider["org"], "payment_received", "karel@example.test", failed, "SMTP 550")
    email(None, "password_reset", "nikdo@example.test", failed, "timeout")
    email(pilot["org"], "reminder", "stara@example.test", failed, "SMTP 451", days=10)

    data = admin.get(URL).data
    assert data["failed_week"] == 2  # The 10 days old failure is outside the week.
    rows = data["results"]
    assert len(rows) == 4 and {"value": "reminder", "label": "Upomínka"} in data["kinds"]
    no_org = next(r for r in rows if r["recipients"] == "nikdo@example.test")
    assert no_org["organization"] is None and no_org["kind_label"] == "Obnova hesla"
    assert no_org["status_label"] == "Chyba odeslání" and no_org["error"] == "timeout"

    def recipients(**params):
        return sorted(r["recipients"] for r in admin.get(URL, params).data["results"])

    assert recipients(failed=1) == [
        "karel@example.test",
        "nikdo@example.test",
        "stara@example.test",
    ]
    assert recipients(organization="none") == ["nikdo@example.test"]
    assert recipients(organization=str(outsider["org"].pk)) == ["karel@example.test"]
    assert recipients(organization="nesmysl") == []
    assert recipients(kind="reminder", failed=1) == ["stara@example.test"]
    assert recipients(q="JANA") == ["jana@example.test"]
    assert recipients(q="Upomínka stara") == []  # Subjects use the kind key here.
    assert recipients(q="reminder stara") == ["stara@example.test"]
