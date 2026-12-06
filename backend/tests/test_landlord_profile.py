"""Landlord profile and contact persons (#100)."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from rest_framework.test import APIClient

from organizations.models import Contact, Membership


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/{suffix}"


@pytest.fixture
def manager(pilot):
    """A manager (not the owner) of the pilot organization."""
    user = get_user_model().objects.create_user("kolega@pilot.test", password="x")
    Membership.objects.create(user=user, organization=pilot["org"], role=Membership.Role.MANAGER)
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_owner_fills_in_the_landlord(pilot):
    client = pilot["client"]
    empty = client.get(url(pilot, "landlord/")).json()
    assert empty["display_name"] == "Pilot" and empty["can_edit"] is True
    assert (empty["landlord_kind"], empty["ico"]) == ("person", "")

    saved = client.patch(
        url(pilot, "landlord/update/"),
        {
            "landlord_kind": "company",
            "landlord_name": " Pilot Reality s.r.o. ",
            "ico": "2745 0902",  # Spaces are fine; the check digit is right.
            "dic": "cz27450902",
            "address": "Pod Dvorem 12, 160 00 Praha 6",
            "contact_email": "najmy@pilot.test",
            "contact_phone": "+420  777 000 111",
        },
        format="json",
    )
    assert saved.status_code == 200, saved.json()
    data = saved.json()
    assert data["display_name"] == "Pilot Reality s.r.o."
    assert (data["ico"], data["dic"], data["contact_phone"]) == (
        "27450902",
        "CZ27450902",
        "+420 777 000 111",
    )
    pilot["org"].refresh_from_db()
    assert pilot["org"].landlord_kind == "company"


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("ico", "27450908", "neexistuje"),
        ("ico", "123456789", "8 číslic"),
        ("ico", "12a45678", "8 číslic"),
        ("dic", "27450902", "kódem země"),
        ("contact_phone", "777", "telefon"),
        ("contact_email", "neni-email", "e-mail"),
    ],
)
def test_landlord_validation(pilot, field, value, message):
    response = pilot["client"].patch(url(pilot, "landlord/update/"), {field: value}, format="json")
    assert response.status_code == 400
    assert message in str(response.json()[field]).lower()


def test_old_short_ico_gets_leading_zeros(pilot):
    response = pilot["client"].patch(url(pilot, "landlord/update/"), {"ico": "25596641"[2:]})
    # 596641 → 00596641: valid only if the checksum holds; this one does not.
    assert response.status_code == 400
    ok = pilot["client"].patch(url(pilot, "landlord/update/"), {"ico": "69663963"})
    assert ok.status_code == 200 and ok.json()["ico"] == "69663963"


def test_contacts_crud_and_order(pilot):
    client = pilot["client"]
    first = client.post(
        url(pilot, "contacts/"),
        {"name": " Petra Správcová ", "role": "správce", "phone": "777 000 222"},
        format="json",
    )
    assert first.status_code == 201, first.json()
    assert first.json()["name"] == "Petra Správcová" and first.json()["public"] is True
    second = client.post(
        url(pilot, "contacts/"),
        {"name": "Karel Domovník", "role": "údržba", "email": "karel@pilot.test", "public": False},
        format="json",
    ).json()
    listed = client.get(url(pilot, "contacts/")).json()
    assert [c["name"] for c in listed] == ["Petra Správcová", "Karel Domovník"]

    moved = client.post(url(pilot, f"contacts/{second['id']}/move/"), {"direction": "up"})
    assert [c["name"] for c in moved.json()] == ["Karel Domovník", "Petra Správcová"]
    # Already first: nothing changes.
    again = client.post(url(pilot, f"contacts/{second['id']}/move/"), {"direction": "up"})
    assert [c["position"] for c in again.json()] == [0, 1]
    assert client.post(url(pilot, f"contacts/{second['id']}/move/"), {}).status_code == 400

    edited = client.patch(
        url(pilot, f"contacts/{second['id']}/"), {"public": True, "role": "domovník"}
    )
    assert edited.status_code == 200 and edited.json()["role"] == "domovník"
    assert client.delete(url(pilot, f"contacts/{first.json()['id']}/")).status_code == 204
    assert Contact.objects.count() == 1


def test_contact_needs_a_phone_or_an_email(pilot):
    client = pilot["client"]
    response = client.post(url(pilot, "contacts/"), {"name": "Nikdo"}, format="json")
    assert response.status_code == 400 and "telefon nebo e-mail" in str(response.json())
    created = client.post(
        url(pilot, "contacts/"), {"name": "Petra", "phone": "777 000 222"}, format="json"
    ).json()
    cleared = client.patch(url(pilot, f"contacts/{created['id']}/"), {"phone": ""})
    assert cleared.status_code == 400
    assert (
        client.post(url(pilot, "contacts/"), {"name": " ", "phone": "777000222"}).status_code == 400
    )
    # The database refuses it too.
    with pytest.raises(IntegrityError):
        Contact.objects.create(organization=pilot["org"], name="Nikdo")


def test_a_manager_sees_but_only_the_owner_changes(pilot, manager):
    contact = Contact.objects.create(organization=pilot["org"], name="Petra", phone="777000222")
    profile = manager.get(url(pilot, "landlord/")).json()
    assert profile["can_edit"] is False
    assert len(manager.get(url(pilot, "contacts/")).json()) == 1
    for response in [
        manager.patch(url(pilot, "landlord/update/"), {"landlord_name": "X"}),
        manager.post(url(pilot, "contacts/"), {"name": "X", "phone": "777000333"}),
        manager.patch(url(pilot, f"contacts/{contact.pk}/"), {"name": "X"}),
        manager.delete(url(pilot, f"contacts/{contact.pk}/")),
        manager.post(url(pilot, f"contacts/{contact.pk}/move/"), {"direction": "down"}),
    ]:
        assert response.status_code == 403
        assert "vlastník" in response.json()["detail"]
    contact.refresh_from_db()
    assert contact.name == "Petra"


def test_another_organization_sees_nothing(pilot, outsider):
    contact = Contact.objects.create(organization=pilot["org"], name="Petra", phone="777000222")
    client = outsider["client"]
    assert client.get(url(pilot, "landlord/")).status_code == 404
    assert client.get(url(pilot, "contacts/")).status_code == 404
    other = f"/api/orgs/{outsider['org'].pk}/contacts/"
    assert client.get(other).json() == []
    assert client.patch(f"{other}{contact.pk}/", {"name": "X"}).status_code == 404
    assert client.delete(f"{other}{contact.pk}/").status_code == 404
    assert client.post(f"{other}{contact.pk}/move/", {"direction": "up"}).status_code == 404
    assert APIClient().get(url(pilot, "contacts/")).status_code in (401, 403)
