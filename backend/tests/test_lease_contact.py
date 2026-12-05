"""Lease contact person: always exactly one of the lease's tenants."""

from leasing.models import Lease, Tenant


def lease_url(p):
    return f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/"


def test_first_tenant_becomes_contact_and_can_change(pilot):
    p = pilot
    lease = p["lease"]
    lease.refresh_from_db()
    assert lease.contact == p["tenant"]

    petr = Tenant.objects.create(
        organization=p["org"], name="Petr Novák", email="petr@example.test"
    )
    lease.tenants.add(petr)
    lease.refresh_from_db()
    assert lease.contact == p["tenant"]  # Adding a co-tenant keeps the contact.

    response = p["client"].patch(lease_url(p), {"contact": petr.pk}, format="json")
    assert response.status_code == 200
    assert response.data["contact_detail"] == {
        "id": petr.pk,
        "name": "Petr Novák",
        "email": "petr@example.test",
        "portal_status": "none",
        "portal_invited_at": None,
    }

    # Removing the contact from the lease hands the role to the remaining tenant.
    response = p["client"].patch(lease_url(p), {"tenants": [p["tenant"].pk]}, format="json")
    assert response.status_code == 200
    assert response.data["contact"] == p["tenant"].pk
    lease.tenants.clear()
    lease.refresh_from_db()
    assert lease.contact is None


def test_contact_must_be_a_tenant_of_the_lease(pilot, outsider):
    p = pilot
    stranger = Tenant.objects.create(organization=p["org"], name="Cizí Nájemník")
    response = p["client"].patch(lease_url(p), {"contact": stranger.pk}, format="json")
    assert response.status_code == 400 and "contact" in response.data
    other_org = Tenant.objects.create(organization=outsider["org"], name="Jiná Organizace")
    response = p["client"].patch(lease_url(p), {"contact": other_org.pk}, format="json")
    assert response.status_code == 400 and "contact" in response.data


def test_new_lease_with_new_tenants_gets_contact(pilot):
    p = pilot
    response = p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/",
        {
            "property": p["parking"].pk,
            "start_date": "2027-01-01",
            "new_tenants": [
                {"name": "Eva Malá", "email": "eva@example.test"},
                {"name": "Jan Malý"},
            ],
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.data["contact_detail"]["name"] == "Eva Malá"
    assert Lease.objects.get(pk=response.data["id"]).contact.name == "Eva Malá"
