"""The tenant's Nastavení page in the portal (#102)."""

import datetime as dt

from allauth.socialaccount.models import SocialAccount
from django.contrib.auth import get_user_model
from django.test import Client

from leasing.models import Lease, Property, Tenant

URL = "/api/portal/settings/"


def login(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def lease_for(org, tenant, name):
    flat = Property.objects.create(organization=org, name=name, address="Jinde 1")
    return Lease.objects.create(
        organization=org,
        property=flat,
        tenant=tenant,
        start_date=dt.date(2026, 6, 1),
        status=Lease.Status.ACTIVE,
        due_day=15,
    )


def test_settings_group_the_emails_per_landlord(pilot, outsider):
    p = pilot
    jana = get_user_model().objects.create_user("jana@example.test", "jana@example.test")
    jana.set_unusable_password()
    jana.save()
    Tenant.objects.filter(pk=p["tenant"].pk).update(user=jana)
    p["tenant"].refresh_from_db()
    lease_for(p["org"], p["tenant"], "Stání G12 nájem")  # Same landlord, same switches.
    other = Tenant.objects.create(
        organization=outsider["org"], name="Jana Nováková", email="jana.n@example.test", user=jana
    )
    lease_for(outsider["org"], other, "Byt 5")
    # Someone else's lease at the same landlord is not shown.
    stranger = Tenant.objects.create(organization=p["org"], name="Cizí", email="cizi@example.test")
    lease_for(p["org"], stranger, "Byt 9")
    SocialAccount.objects.create(user=jana, provider="google", uid="g-1")

    data = login(jana).get(URL).json()
    assert (data["email"], data["google"], data["has_password"]) == (
        "jana@example.test",
        True,
        False,
    )
    groups = [(g["landlord"], g["leases"], g["email"]) for g in data["landlords"]]
    assert groups == [
        ("Druhá správa", ["Byt 5"], "jana.n@example.test"),
        ("Pilot", ["Byt 2B", "Stání G12 nájem"], "jana@example.test"),
    ]
    pilot_group = data["landlords"][1]
    assert [i["kind"] for i in pilot_group["items"]] == ["payment_received"]

    # The switch is saved through the lease the group names and shows for the whole landlord.
    client = login(jana)
    patch = client.patch(
        f"/api/portal/leases/{pilot_group['lease']}/notifications/",
        {"payment_received": False},
        "application/json",
    )
    assert patch.status_code == 200
    after = client.get(URL).json()["landlords"]
    assert [g["items"][0]["enabled"] for g in after] == [True, False]


def test_settings_need_a_login_and_show_nothing_of_others(pilot):
    assert Client().get(URL).status_code in (401, 403)
    nobody = get_user_model().objects.create_user("nikdo@example.test", "nikdo@example.test")
    data = login(nobody).get(URL).json()
    assert data["landlords"] == [] and data["google"] is False
