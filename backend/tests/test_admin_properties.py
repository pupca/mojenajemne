"""Administrace → nemovitosti organizace (#119)."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from administration.models import AuditEntry
from leasing.models import Property
from organizations.models import Organization


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return client


def url(p, suffix=""):
    return f"/api/admin/organizations/{p['org'].pk}/properties/{suffix}"


def texts():
    return list(
        AuditEntry.objects.filter(action=AuditEntry.Action.CHANGE_PROPERTY)
        .order_by("created_at")
        .values_list("detail", flat=True)
    )


def test_only_a_superadmin_suspended_too_and_isolated(pilot, outsider, admin):
    assert pilot["client"].get(url(pilot)).status_code == 404
    assert pilot["client"].post(url(pilot), {"name": "X"}).status_code == 404
    Organization.objects.filter(pk=pilot["org"].pk).update(suspended_at=dt.datetime.now(dt.UTC))
    rows = {r["name"]: r for r in admin.get(url(pilot)).data}
    assert rows["Byt 2B"]["leases"] == 1 and rows["Byt 2B"]["occupancy"] == "occupied"
    assert rows["Stání G12"]["leases"] == 0
    detail = admin.get(url(pilot, f"{pilot['lease'].property_id}/")).data
    assert detail["organization"]["name"] == "Pilot"
    assert [lease["id"] for lease in detail["leases"]] == [pilot["lease"].pk]
    foreign = f"/api/admin/organizations/{outsider['org'].pk}/properties/{pilot['parking'].pk}/"
    assert admin.get(foreign).status_code == 404
    assert admin.delete(foreign).status_code == 404


def test_create_edit_delete_and_audit(pilot, admin):
    assert admin.post(url(pilot), {"name": "  "}, format="json").status_code == 400
    created = admin.post(
        url(pilot), {"name": "Byt 4D", "address": "Pod Dvorem 12", "kind": "flat"}, format="json"
    )
    assert created.status_code == 201
    pid = created.data["id"]
    prop = Property.objects.get(pk=pid)
    assert prop.organization_id == pilot["org"].pk

    assert admin.patch(url(pilot, f"{pid}/"), {"area": "-3"}, format="json").status_code == 400
    edited = admin.patch(
        url(pilot, f"{pid}/"),
        {"name": "Byt 4D (podkroví)", "status": "inactive", "area": "48.5"},
        format="json",
    )
    assert edited.status_code == 200 and edited.data["occupancy"] == "inactive"

    assert admin.delete(url(pilot, f"{pid}/")).status_code == 204
    assert not Property.objects.filter(pk=pid).exists()
    log = texts()
    assert log[0] == "Nová nemovitost Byt 4D (Byt)"
    assert "název Byt 4D → Byt 4D (podkroví)" in log[1] and "stav V nabídce → Mimo provoz" in log[1]
    assert "plocha — → 48.5" in log[1]
    assert log[2] == "Smazaná nemovitost Byt 4D (podkroví) (fotky 0)"


def test_a_property_with_a_lease_stays(pilot, admin):
    response = admin.delete(url(pilot, f"{pilot['lease'].property_id}/"))
    assert response.status_code == 409 and "Nejdřív je smažte" in response.data["detail"]
    assert Property.objects.filter(pk=pilot["lease"].property_id).exists()
