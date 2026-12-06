"""Administrace → nájemníci organizace (#120)."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.test import APIClient

from administration.models import AuditEntry
from leasing.models import Tenant
from organizations.models import Organization


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return client


def url(p, suffix=""):
    return f"/api/admin/organizations/{p['org'].pk}/tenants/{suffix}"


def detail(p, suffix=""):
    return url(p, f"{p['tenant'].pk}/{suffix}")


def texts():
    return list(
        AuditEntry.objects.filter(action=AuditEntry.Action.CHANGE_TENANT)
        .order_by("created_at")
        .values_list("detail", flat=True)
    )


def test_only_a_superadmin_and_isolated(pilot, outsider, admin):
    assert pilot["client"].get(url(pilot)).status_code == 404
    assert pilot["client"].patch(detail(pilot), {"phone": "1"}).status_code == 404
    rows = admin.get(url(pilot)).data
    assert [r["name"] for r in rows] == ["Jana Nováková"]
    assert "id_number" not in rows[0]  # Sensitive fields only in the detail, as in the app.
    data = admin.get(detail(pilot)).data
    assert data["organization"]["name"] == "Pilot" and len(data["leases"]) == 1
    foreign = f"/api/admin/organizations/{outsider['org'].pk}/tenants/{pilot['tenant'].pk}/"
    assert admin.get(foreign).status_code == 404


def test_edit_validates_like_the_app_and_audits_without_identity(pilot, admin):
    assert admin.patch(detail(pilot), {"email": ""}, format="json").status_code == 400
    bad = admin.patch(detail(pilot), {"id_kind": "birth_number", "id_number": "12"}, format="json")
    assert bad.status_code == 400 and "id_number" in bad.data
    response = admin.patch(
        detail(pilot),
        {
            "phone": "777 000 999",
            "id_kind": "birth_number",
            "id_number": "9001011234",
            "note": "Platí v hotovosti",
        },
        format="json",
    )
    assert response.status_code == 200, response.data
    assert response.data["id_number"] == "900101/1234"
    [entry] = texts()
    assert "telefon 777 000 001 → 777 000 999" in entry
    assert "číslo dokladu změněno" in entry and "datum narození změněno" in entry
    assert "900101" not in entry and "1990" not in entry


def test_portal_invite_and_suspended(pilot, admin):
    response = admin.post(detail(pilot, "portal-invite/"))
    assert response.status_code == 200 and response.data["portal_status"] != "none"
    assert [m.to for m in mail.outbox] == [["jana@example.test"]]
    assert "pozvánka do portálu" in texts()[-1]
    Organization.objects.filter(pk=pilot["org"].pk).update(suspended_at=dt.datetime.now(dt.UTC))
    assert admin.get(detail(pilot)).status_code == 200  # Still editable.
    assert admin.post(detail(pilot, "portal-invite/")).status_code == 409
    assert len(mail.outbox) == 1


def test_delete_only_without_leases(pilot, admin):
    assert admin.delete(detail(pilot)).status_code == 409
    lonely = Tenant.objects.create(organization=pilot["org"], name="Petr Bez Smlouvy")
    assert admin.post(url(pilot, f"{lonely.pk}/portal-invite/")).status_code == 400
    assert admin.delete(url(pilot, f"{lonely.pk}/")).status_code == 204
    assert not Tenant.objects.filter(pk=lonely.pk).exists()
    assert texts()[-1] == "Smazaný nájemník Petr Bez Smlouvy"
