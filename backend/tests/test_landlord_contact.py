"""Kontakt na pronajímatele v portálu a v e-mailech nájemníkům (#101)."""

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client

import mailing
from leasing.models import Tenant
from mailing import Email
from organizations.models import Contact, Organization

JANA = "jana@example.test"


@pytest.fixture(autouse=True)
def setup(settings, pilot):
    settings.APP_BASE_URL = "http://app.test"
    pilot["user"].email = "spravce@pilot.test"
    pilot["user"].save()


@pytest.fixture
def jana(pilot):
    user = get_user_model().objects.create_user(JANA, JANA)
    Tenant.objects.filter(pk=pilot["tenant"].pk).update(user=user)
    client = Client()
    client.force_login(user)
    return client


def profile(p, **fields):
    defaults = {
        "landlord_kind": "company",
        "landlord_name": "Pilot Reality s.r.o.",
        "ico": "27450902",
        "address": "Pod Dvorem 12, Praha 6",
        "contact_email": "najmy@pilot.test",
        "contact_phone": "+420 777 000 111",
    }
    Organization.objects.filter(pk=p["org"].pk).update(**(defaults | fields))
    p["org"].refresh_from_db()


def contacts(p):
    Contact.objects.create(
        organization=p["org"], name="Petra Správcová", role="správce", phone="777 000 222"
    )
    Contact.objects.create(
        organization=p["org"],
        name="Karel Interní",
        email="karel@pilot.test",
        public=False,
        position=1,
    )


def portal_landlord(p, client):
    response = client.get(f"/api/portal/leases/{p['lease'].pk}/")
    assert response.status_code == 200
    return response.json()["landlord"]


def test_portal_shows_the_landlord_and_only_shown_contacts(pilot, jana):
    profile(pilot)
    contacts(pilot)
    landlord = portal_landlord(pilot, jana)
    assert landlord == {
        "kind": "company",
        "name": "Pilot Reality s.r.o.",
        "ico": "27450902",
        "dic": "",
        "address": "Pod Dvorem 12, Praha 6",
        "email": "najmy@pilot.test",
        "phone": "+420 777 000 111",
        "contacts": [
            {"name": "Petra Správcová", "role": "správce", "phone": "777 000 222", "email": ""}
        ],
    }
    assert "karel" not in str(landlord).lower()


def test_without_a_profile_the_owner_email_stands_in(pilot, jana):
    landlord = portal_landlord(pilot, jana)
    assert (landlord["name"], landlord["email"], landlord["contacts"]) == (
        "Pilot",
        "spravce@pilot.test",
        [],
    )
    # A shown contact is enough: then the owner's own e-mail is not handed out.
    Contact.objects.create(organization=pilot["org"], name="Petra", phone="777000222")
    assert portal_landlord(pilot, jana)["email"] == ""


def test_tenant_email_replies_go_to_the_landlord(pilot, django_capture_on_commit_callbacks):
    profile(pilot)
    contacts(pilot)
    with django_capture_on_commit_callbacks(execute=True):
        pilot["client"].post(
            f"/api/orgs/{pilot['org'].pk}/payments/",
            {"lease": pilot["lease"].pk, "received_on": "2026-12-03", "amount": 10_000_00},
            format="json",
        )
    (message,) = [m for m in mail.outbox if m.to == [JANA]]
    assert message.reply_to == ["najmy@pilot.test"]
    assert "odpověď dostane Pilot Reality s.r.o." in message.body
    assert "Pronajímatel: Pilot Reality s.r.o., +420 777 000 111, najmy@pilot.test" in message.body
    assert "Petra Správcová (správce): 777 000 222" in message.body
    html = message.alternatives[0][0]
    assert "Petra Správcová (správce): 777 000 222" in html
    assert "karel" not in message.body.lower() and "karel" not in html.lower()
    assert "neodpovídejte" not in message.body


def test_reply_to_falls_back_to_a_shown_contact_then_the_owner(pilot):
    from organizations.landlord import address_tenant

    profile(pilot, contact_email="", contact_phone="")
    Contact.objects.create(
        organization=pilot["org"], name="Skrytá", email="skryta@pilot.test", public=False
    )
    Contact.objects.create(
        organization=pilot["org"], name="Účetní", email="ucetni@pilot.test", position=1
    )
    assert address_tenant(Email("S", ["p"]), pilot["org"]).reply_to == "ucetni@pilot.test"
    Contact.objects.all().delete()
    assert address_tenant(Email("S", ["p"]), pilot["org"]).reply_to == "spravce@pilot.test"


def test_names_from_the_profile_cannot_add_markup(pilot):
    from organizations.landlord import address_tenant

    profile(pilot, landlord_name="<b>Pilot</b>")
    email = address_tenant(Email("S", ["p"]), pilot["org"])
    mailing.send(email, [JANA])
    html = mail.outbox[-1].alternatives[0][0]
    assert "<b>Pilot</b>" not in html and "&lt;b&gt;Pilot&lt;/b&gt;" in html


def test_e_mails_to_managers_stay_without_reply_to(pilot):
    mailing.send(Email("Pro správce", ["Platba čeká."], organization="Pilot"), ["a@pilot.test"])
    message = mail.outbox[-1]
    assert message.reply_to == [] and "Na tento e-mail neodpovídejte." in message.body
