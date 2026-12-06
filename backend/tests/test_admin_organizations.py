"""Administrace: an organization's detail, founding one and its members (#90)."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client
from rest_framework.test import APIClient

from administration.models import AuditEntry
from organizations.models import Membership, Organization

ORGS = "/api/admin/organizations/"


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return {"user": user, "client": client}


def actions():
    return list(AuditEntry.objects.order_by("created_at").values_list("action", flat=True))


def test_only_a_superadmin_reaches_the_detail_and_members(pilot, outsider, admin):
    org = pilot["org"].pk
    members = f"{ORGS}{org}/members/"
    owner = Membership.objects.get(organization=org)
    for client in (pilot["client"], outsider["client"]):  # Even the organization's own owner.
        assert client.get(f"{ORGS}{org}/").status_code == 404
        assert client.patch(f"{ORGS}{org}/", {"name": "X"}, format="json").status_code == 404
        assert client.post(ORGS, {"name": "X", "owner_email": "a@b.test"}).status_code == 404
        assert client.get(members).status_code == 404
        assert client.delete(f"{members}{owner.pk}/").status_code == 404
    assert Organization.objects.get(pk=org).name == "Pilot"
    assert Membership.objects.filter(pk=owner.pk).exists()
    assert admin["client"].get(f"{ORGS}{org}/").status_code == 200
    assert admin["client"].get(f"{ORGS}00000000-0000-0000-0000-000000000000/").status_code == 404


def test_detail_shows_the_address_members_and_settings(pilot, admin):
    data = admin["client"].get(f"{ORGS}{pilot['org'].pk}/").data
    assert data["name"] == "Pilot" and data["owners"] == ["spravce@pilot.test"]
    assert data["inbound_address"] == pilot["org"].inbound_address
    assert data["settings"]["reminders_enabled"] is pilot["org"].reminders_enabled
    listed = admin["client"].get(f"{ORGS}{pilot['org'].pk}/members/").data
    assert [(m["email"], m["role"], m["is_me"]) for m in listed] == [
        ("spravce@pilot.test", "owner", False)
    ]


def test_founding_an_organization_invites_its_owner_who_then_signs_in(admin):
    mail.outbox.clear()
    response = admin["client"].post(
        ORGS,
        {"name": " Nová správa ", "owner_email": "Vlastnik@Nova.test", "owner_name": "Eva Nová"},
        format="json",
    )
    assert response.status_code == 201
    org = Organization.objects.get(pk=response.data["id"])
    assert org.name == "Nová správa" and response.data["owners"] == ["vlastnik@nova.test"]
    owner = Membership.objects.get(organization=org)
    assert owner.role == Membership.Role.OWNER and owner.invited_by == admin["user"]
    assert (owner.user.first_name, owner.user.last_name) == ("Eva", "Nová")
    entry = AuditEntry.objects.get(action=AuditEntry.Action.CREATE_ORGANIZATION)
    assert (entry.organization, entry.target_email, entry.actor) == (
        org,
        "vlastnik@nova.test",
        admin["user"],
    )

    # The invitation sets a password; then the owner signs in and sees the organization.
    assert mail.outbox[-1].to == ["vlastnik@nova.test"]
    link = re.search(r"/heslo/([^/\s]+)/([^/\s\"]+)", mail.outbox[-1].body)
    client = Client()
    set_password = client.post(
        "/api/auth/password/set/",
        {"uid": link[1], "token": link[2], "password": "Dlouhe-heslo-2026"},
        content_type="application/json",
    )
    assert set_password.status_code == 200, set_password.content
    login = Client().post(
        "/api/auth/login/",
        {"username": "vlastnik@nova.test", "password": "Dlouhe-heslo-2026"},
        content_type="application/json",
    )
    assert login.status_code == 200
    assert [o["name"] for o in login.json()["organizations"]] == ["Nová správa"]


def test_founding_fails_whole_on_a_bad_owner(admin):
    before = Organization.objects.count()
    mail.outbox.clear()
    bad = admin["client"].post(ORGS, {"name": "Nová", "owner_email": "neni-email"}, format="json")
    assert bad.status_code == 400 and "owner_email" in bad.data
    blank = admin["client"].post(ORGS, {"name": "  ", "owner_email": "a@b.test"}, format="json")
    assert blank.status_code == 400 and "name" in blank.data
    assert Organization.objects.count() == before and not mail.outbox and actions() == []


def test_rename_and_settings_are_saved_and_audited(pilot, admin):
    url = f"{ORGS}{pilot['org'].pk}/"
    response = admin["client"].patch(
        url,
        {"name": "Pilot s.r.o.", "reminders_enabled": True, "reminder_after_days": 10},
        format="json",
    )
    assert response.status_code == 200
    org = Organization.objects.get(pk=pilot["org"].pk)
    assert (org.name, org.reminders_enabled, org.reminder_after_days) == ("Pilot s.r.o.", True, 10)
    entry = AuditEntry.objects.get(action=AuditEntry.Action.UPDATE_ORGANIZATION)
    assert entry.organization == org and "název: Pilot → Pilot s.r.o." in entry.detail
    assert "upomínky dlužníkům: ne → ano" in entry.detail
    # Nothing changed: no new audit entry; invalid values are refused.
    admin["client"].patch(url, {"name": "Pilot s.r.o."}, format="json")
    assert actions() == ["update_organization"]
    assert admin["client"].patch(url, {"reminder_after_days": 0}, format="json").status_code == 400


def test_member_actions_work_like_for_the_owner_and_keep_an_owner(pilot, admin):
    client = admin["client"]
    url = f"{ORGS}{pilot['org'].pk}/members/"
    owner = Membership.objects.get(organization=pilot["org"])

    # The only owner can be neither demoted nor removed.
    demote = client.patch(f"{url}{owner.pk}/", {"role": "manager"}, format="json")
    assert demote.status_code == 400 and "vlastníka" in demote.data["detail"][0]
    assert client.delete(f"{url}{owner.pk}/").status_code == 400

    mail.outbox.clear()
    invited = client.post(url, {"email": "novy@pilot.test", "role": "manager"}, format="json")
    assert invited.status_code == 201 and mail.outbox[-1].to == ["novy@pilot.test"]
    new = Membership.objects.get(pk=invited.data["id"])
    again = client.post(url, {"email": "novy@pilot.test"}, format="json")
    assert again.status_code == 400 and "email" in again.data

    assert client.patch(f"{url}{new.pk}/", {"role": "owner"}, format="json").status_code == 200
    assert client.patch(f"{url}{owner.pk}/", {"role": "manager"}, format="json").status_code == 200
    assert client.post(f"{url}{new.pk}/resend/").status_code == 200
    assert client.delete(f"{url}{owner.pk}/").status_code == 204
    assert list(Membership.objects.filter(organization=pilot["org"])) == [new]
    assert actions() == [
        "invite_member",
        "change_role",
        "change_role",
        "resend_invite",
        "remove_member",
    ]
    assert set(AuditEntry.objects.values_list("organization", flat=True)) == {pilot["org"].pk}
    # A membership of another organization is not reachable through this one.
    other = Membership.objects.exclude(organization=pilot["org"]).first()
    if other is not None:
        assert client.delete(f"{url}{other.pk}/").status_code == 404
