"""Lease contact person: always the first tenant, with an e-mail and a phone (#58)."""

from leasing.models import Lease, Tenant


def lease_url(p):
    return f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/"


def new_lease(p, **data):
    return p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/",
        {"property": p["parking"].pk, "start_date": "2027-01-01", **data},
        format="json",
    )


def test_contact_is_the_first_tenant_and_cannot_be_chosen(pilot):
    p = pilot
    lease = p["lease"]
    lease.refresh_from_db()
    assert lease.contact == p["tenant"]

    petr = Tenant.objects.create(
        organization=p["org"], name="Petr Novák", email="petr@example.test", phone="777 111 222"
    )
    lease.tenants.add(petr)
    lease.refresh_from_db()
    assert lease.contact == p["tenant"]  # Adding a co-tenant keeps the contact.

    refused = p["client"].patch(lease_url(p), {"contact": petr.pk}, format="json")
    assert refused.status_code == 400 and "první nájemník" in str(refused.data["contact"])

    # The order of the tenants decides: the first one is the contact, listed first.
    response = p["client"].patch(
        lease_url(p), {"tenants": [petr.pk, p["tenant"].pk]}, format="json"
    )
    assert response.status_code == 200, response.data
    assert response.data["contact"] == petr.pk
    assert response.data["contact_detail"] == {
        "id": petr.pk,
        "name": "Petr Novák",
        "email": "petr@example.test",
        "phone": "777 111 222",
        "portal_status": "none",
        "portal_invited_at": None,
    }
    assert [t["id"] for t in response.data["tenant_list"]] == [petr.pk, p["tenant"].pk]

    lease.tenants.clear()
    lease.refresh_from_db()
    assert lease.contact is None


def test_new_tenants_first_needs_email_and_phone(pilot):
    p = pilot
    missing = new_lease(p, new_tenants=[{"name": "Eva Malá"}, {"name": "Jan Malý"}])
    assert missing.status_code == 400
    first, second = missing.data["new_tenants"]
    assert set(first) == {"email", "phone"} and second == {}
    assert not Lease.objects.filter(property=p["parking"]).exists()

    # Co-tenants need neither.
    created = new_lease(
        p,
        new_tenants=[
            {"name": "Eva Malá", "email": "eva@example.test", "phone": "+420 777 000 111"},
            {"name": "Jan Malý"},
        ],
    )
    assert created.status_code == 201, created.data
    assert created.data["contact_detail"]["name"] == "Eva Malá"
    assert Lease.objects.get(pk=created.data["id"]).contact.name == "Eva Malá"


def test_existing_tenant_without_phone_cannot_be_first(pilot):
    p = pilot
    bez = Tenant.objects.create(organization=p["org"], name="Bez Telefonu", email="b@example.test")
    refused = new_lease(p, tenants=[bez.pk])
    assert refused.status_code == 400 and "Bez Telefonu" in str(refused.data["tenants"])
    # As a co-tenant it is fine.
    assert new_lease(p, tenants=[p["tenant"].pk, bez.pk]).status_code == 201
    refused = p["client"].patch(lease_url(p), {"tenants": [bez.pk]}, format="json")
    assert refused.status_code == 400 and "tenants" in refused.data


def test_contact_keeps_email_and_phone_when_edited(pilot):
    p = pilot
    url = f"/api/orgs/{p['org'].pk}/tenants/{p['tenant'].pk}/"
    refused = p["client"].patch(url, {"phone": "  "}, format="json")
    assert refused.status_code == 400 and set(refused.data) == {"phone"}
    # A tenant who is no one's contact may leave them empty.
    other = Tenant.objects.create(organization=p["org"], name="Jen Info", phone="1")
    response = p["client"].patch(
        f"/api/orgs/{p['org'].pk}/tenants/{other.pk}/", {"phone": ""}, format="json"
    )
    assert response.status_code == 200
