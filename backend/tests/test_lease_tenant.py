"""One tenant per lease; the other people renting are co-tenants, details of the lease (#78)."""

from leasing.models import Lease, LeaseCoTenant, Tenant


def leases_url(p):
    return f"/api/orgs/{p['org'].pk}/leases/"


def lease_url(p):
    return f"{leases_url(p)}{p['lease'].pk}/"


def new_lease(p, **data):
    return p["client"].post(
        leases_url(p),
        {"property": p["parking"].pk, "start_date": "2027-01-01", **data},
        format="json",
    )


def test_lease_needs_exactly_one_tenant(pilot):
    p = pilot
    missing = new_lease(p)
    assert missing.status_code == 400 and "tenant" in missing.data
    both = new_lease(
        p,
        tenant=p["tenant"].pk,
        new_tenant={"name": "Eva Malá", "email": "eva@example.test", "phone": "777 000 111"},
    )
    assert both.status_code == 400 and "tenant" in both.data
    refused = p["client"].patch(lease_url(p), {"new_tenant": {"name": "Eva Malá"}}, format="json")
    assert refused.status_code == 400 and "new_tenant" in refused.data


def test_new_tenant_needs_email_and_phone(pilot):
    p = pilot
    missing = new_lease(p, new_tenant={"name": "Eva Malá"})
    assert missing.status_code == 400
    assert set(missing.data["new_tenant"]) == {"email", "phone"}
    assert not Lease.objects.filter(property=p["parking"]).exists()

    bez = Tenant.objects.create(organization=p["org"], name="Bez Telefonu", email="b@example.test")
    refused = new_lease(p, tenant=bez.pk)
    assert refused.status_code == 400 and "Bez Telefonu" in str(refused.data["tenant"])
    refused = p["client"].patch(lease_url(p), {"tenant": bez.pk}, format="json")
    assert refused.status_code == 400 and "tenant" in refused.data


def test_co_tenants_are_lease_details_not_tenants(pilot):
    p = pilot
    created = new_lease(
        p,
        new_tenant={"name": "Eva Malá", "email": "eva@example.test", "phone": "+420 777 000 111"},
        co_tenants=[
            {"name": "  Jan Malý ", "id_kind": "passport", "id_number": "X123"},
            {"name": "Ota Malý"},
        ],
    )
    assert created.status_code == 201, created.data
    assert created.data["tenant_detail"]["name"] == "Eva Malá"
    assert created.data["tenant_names"] == "Eva Malá, Jan Malý, Ota Malý"
    assert [c["name"] for c in created.data["co_tenants"]] == ["Jan Malý", "Ota Malý"]
    assert created.data["co_tenants"][0]["id_number"] == "X123"
    # Co-tenants are no tenants: they are not listed and have no portal.
    names = [t["name"] for t in p["client"].get(f"/api/orgs/{p['org'].pk}/tenants/").data]
    assert "Eva Malá" in names and "Jan Malý" not in names
    assert not Tenant.objects.filter(name="Jan Malý").exists()

    # Sending the list replaces it, in the order sent; leaving it out keeps it.
    url = f"{leases_url(p)}{created.data['id']}/"
    response = p["client"].patch(url, {"co_tenants": [{"name": "Ota Malý"}]}, format="json")
    assert response.status_code == 200, response.data
    assert [c["name"] for c in response.data["co_tenants"]] == ["Ota Malý"]
    response = p["client"].patch(url, {"due_day": 5}, format="json")
    assert [c["name"] for c in response.data["co_tenants"]] == ["Ota Malý"]

    refused = p["client"].patch(url, {"co_tenants": [{"name": " "}]}, format="json")
    assert refused.status_code == 400 and "co_tenants" in refused.data
    refused = p["client"].patch(
        url,
        {"co_tenants": [{"name": "Ota Malý", "id_kind": "birth_number", "id_number": "abc"}]},
        format="json",
    )
    assert refused.status_code == 400 and "co_tenants" in refused.data

    assert p["client"].patch(url, {"co_tenants": []}, format="json").status_code == 200
    assert not LeaseCoTenant.objects.filter(lease_id=created.data["id"]).exists()


def test_tenant_detail_and_change(pilot):
    p = pilot
    petr = Tenant.objects.create(
        organization=p["org"], name="Petr Novák", email="petr@example.test", phone="777 111 222"
    )
    response = p["client"].patch(lease_url(p), {"tenant": petr.pk}, format="json")
    assert response.status_code == 200, response.data
    assert response.data["tenant"] == petr.pk
    assert response.data["tenant_detail"] == {
        "id": petr.pk,
        "name": "Petr Novák",
        "email": "petr@example.test",
        "phone": "777 111 222",
        "portal_status": "none",
        "portal_invited_at": None,
    }


def test_tenant_keeps_email_and_phone_when_edited(pilot):
    p = pilot
    url = f"/api/orgs/{p['org'].pk}/tenants/{p['tenant'].pk}/"
    refused = p["client"].patch(url, {"phone": "  "}, format="json")
    assert refused.status_code == 400 and set(refused.data) == {"phone"}
    # A tenant without a lease may leave them empty.
    other = Tenant.objects.create(organization=p["org"], name="Jen Info", phone="1")
    response = p["client"].patch(
        f"/api/orgs/{p['org'].pk}/tenants/{other.pk}/", {"phone": ""}, format="json"
    )
    assert response.status_code == 200
