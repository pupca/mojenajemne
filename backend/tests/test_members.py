"""People in an organization: owners invite, change roles and remove; managers only look."""

from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.test import APIClient

from organizations.models import Membership


def url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/members/{suffix}"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_owner_invites_a_new_person(pilot, settings):
    settings.APP_BASE_URL = "http://app.test"
    p = pilot
    p["user"].first_name, p["user"].last_name = "Petra", "Správcová"
    p["user"].save()
    response = p["client"].post(
        url(p), {"email": " Eva.Mala@Example.test ", "name": "Eva Malá"}, format="json"
    )
    assert response.status_code == 201
    assert response.data["email"] == "eva.mala@example.test"
    assert response.data["name"] == "Eva Malá"
    assert response.data["role"] == "manager" and response.data["status"] == "invited"
    eva = get_user_model().objects.get(email="eva.mala@example.test")
    assert not eva.has_usable_password()
    message = mail.outbox[-1]
    assert message.to == ["eva.mala@example.test"]
    assert message.subject == "Pozvánka do organizace Pilot"
    assert "Petra Správcová vás zve do organizace Pilot" in message.body
    assert "http://app.test/heslo/" in message.body
    html = message.alternatives[0][0]
    assert "<strong>Petra Správcová</strong> vás zve" in html and ">Nastavit heslo</a>" in html

    again = p["client"].post(url(p), {"email": "eva.mala@example.test"}, format="json")
    assert again.status_code == 400 and "už v organizaci" in again.data["email"][0]
    bad = p["client"].post(url(p), {"email": "eva"}, format="json")
    assert bad.status_code == 400 and "email" in bad.data


def test_existing_account_gets_a_login_link(pilot, outsider):
    p = pilot
    karel = get_user_model().objects.get(username="spravce@druha.test")
    response = p["client"].post(
        url(p), {"email": "spravce@druha.test", "role": "owner"}, format="json"
    )
    assert response.status_code == 201 and response.data["role"] == "owner"
    assert "/heslo/" not in mail.outbox[-1].body and "/prehled" in mail.outbox[-1].body
    assert set(karel.memberships.values_list("organization__name", flat=True)) == {
        "Pilot",
        "Druhá správa",
    }


def test_roles_removal_and_resend(pilot):
    p = pilot
    eva = p["client"].post(url(p), {"email": "eva@example.test"}, format="json").data
    response = p["client"].patch(url(p, f"{eva['id']}/"), {"role": "owner"}, format="json")
    assert response.status_code == 200 and response.data["role_label"] == "Vlastník organizace"
    sent = len(mail.outbox)
    assert p["client"].post(url(p, f"{eva['id']}/resend/")).status_code == 200
    assert len(mail.outbox) == sent + 1

    me = Membership.objects.get(user=p["user"])
    response = p["client"].patch(url(p, f"{me.pk}/"), {"role": "manager"}, format="json")
    assert response.status_code == 400 and "Svoji roli" in response.data["detail"][0]
    assert p["client"].delete(url(p, f"{me.pk}/")).status_code == 400

    assert p["client"].delete(url(p, f"{eva['id']}/")).status_code == 204
    assert not Membership.objects.filter(pk=eva["id"]).exists()
    # The account stays (it may belong to other organizations or the tenant portal).
    assert get_user_model().objects.filter(email="eva@example.test").exists()


def test_managers_see_people_but_cannot_manage_them(pilot):
    p = pilot
    eva = p["client"].post(url(p), {"email": "eva@example.test"}, format="json").data
    manager = get_user_model().objects.get(email="eva@example.test")
    client = client_for(manager)
    listing = client.get(url(p))
    assert listing.status_code == 200
    assert {m["email"]: m["is_me"] for m in listing.data} == {
        "eva@example.test": True,
        "spravce@pilot.test": False,
    }
    assert client.post(url(p), {"email": "x@example.test"}, format="json").status_code == 403
    owner = Membership.objects.get(user=p["user"])
    assert client.delete(url(p, f"{owner.pk}/")).status_code == 403
    assert (
        client.patch(url(p, f"{eva['id']}/"), {"role": "owner"}, format="json").status_code == 403
    )


def test_other_organizations_people_are_out_of_reach(pilot, outsider):
    p = pilot
    assert outsider["client"].get(url(p)).status_code == 404
    theirs = Membership.objects.get(organization=outsider["org"])
    response = p["client"].delete(f"/api/orgs/{p['org'].pk}/members/{theirs.pk}/")
    assert response.status_code == 404
    assert Membership.objects.filter(pk=theirs.pk).exists()
