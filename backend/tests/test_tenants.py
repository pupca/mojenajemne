"""Tenants as people, property history and occupancy (Nemovitosti / Nájemníci in the app)."""

import datetime as dt

from django.utils import timezone

from leasing.models import Lease, Property, Tenant

KC = 100


def org_url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/{suffix}"


def test_lease_needs_a_tenant(pilot):
    p = pilot
    response = p["client"].post(
        org_url(p, "leases/"),
        {"property": p["parking"].pk, "start_date": "2027-01-01"},
        format="json",
    )
    assert response.status_code == 400
    assert "tenants" in response.data


def test_lease_with_existing_and_new_cotenant(pilot):
    p = pilot
    response = p["client"].post(
        org_url(p, "leases/"),
        {
            "property": p["parking"].pk,
            "tenants": [p["tenant"].pk],
            "new_tenants": [{"name": "  Václav Dvořák ", "phone": "+420 600 000 003"}],
            "start_date": "2027-01-01",
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.data["tenant_names"] == "Jana Nováková, Václav Dvořák"
    assert [t for t in response.data["tenants"]] == [
        p["tenant"].pk,
        Tenant.objects.get(name="Václav Dvořák").pk,
    ]
    # Jana now has two leases.
    assert p["tenant"].leases.count() == 2


def test_tenant_list_shows_leases_and_debt(pilot):
    p = pilot
    p["client"].post(f"{org_url(p)}leases/{p['lease'].pk}/charges/generate/", {"period": "2026-06"})
    p["client"].post(
        org_url(p, "payments/"),
        {"lease": p["lease"].pk, "received_on": "2026-06-20", "amount": 20_000 * KC},
        format="json",
    )
    Tenant.objects.create(organization=p["org"], name="Bez smlouvy")
    rows = {row["name"]: row for row in p["client"].get(org_url(p, "tenants/")).data}
    jana = rows["Jana Nováková"]
    assert jana["outstanding"] == 8_000 * KC
    assert jana["overdue"] == 8_000 * KC  # June is long past due.
    assert [lease["property_name"] for lease in jana["leases"]] == ["Byt 2B"]
    assert jana["leases"][0]["current"] is True
    assert rows["Bez smlouvy"]["leases"] == [] and rows["Bez smlouvy"]["outstanding"] == 0

    detail = p["client"].get(org_url(p, f"tenants/{p['tenant'].pk}/")).data
    assert detail["outstanding"] == 8_000 * KC


def test_property_history_and_occupancy(pilot):
    p = pilot
    flat = p["lease"].property
    former = Lease.objects.create(
        organization=p["org"],
        property=flat,
        start_date=dt.date(2024, 3, 1),
        end_date=dt.date(2025, 12, 31),
        status=Lease.Status.ENDED,
    )
    former.tenants.add(Tenant.objects.create(organization=p["org"], name="Tomáš Beneš"))

    detail = p["client"].get(org_url(p, f"properties/{flat.pk}/")).data
    assert detail["occupancy"] == "occupied"
    assert detail["current_lease"]["tenant_names"] == "Jana Nováková"
    assert [lease["tenant_names"] for lease in detail["leases"]] == ["Jana Nováková", "Tomáš Beneš"]

    rows = {u["name"]: u for u in p["client"].get(org_url(p, "properties/")).data}
    assert rows["Byt 2B"]["occupancy"] == "occupied"
    assert rows["Stání G12"]["occupancy"] == "vacant" and rows["Stání G12"]["current_lease"] is None


def test_ended_or_future_lease_leaves_property_vacant(pilot):
    p = pilot
    lease = p["lease"]
    lease.start_date = timezone.localdate() + dt.timedelta(days=30)
    lease.save()
    url = org_url(p, f"properties/{lease.property_id}/")
    assert p["client"].get(url).data["occupancy"] == "vacant"
    Property.objects.filter(pk=lease.property_id).update(status=Property.Status.INACTIVE)
    assert p["client"].get(url).data["occupancy"] == "inactive"


def test_property_crud_and_protection(pilot):
    p = pilot
    created = p["client"].post(
        org_url(p, "properties/"),
        {"name": "Garáž 7", "address": "Krátká 7, Praha", "kind": "garage"},
        format="json",
    )
    assert created.status_code == 201, created.data
    assert created.data["occupancy"] == "vacant"
    assert (
        p["client"].post(org_url(p, "properties/"), {"name": " "}, format="json").status_code == 400
    )
    edited = p["client"].patch(
        org_url(p, f"properties/{created.data['id']}/"), {"name": "Garáž 7B"}, format="json"
    )
    assert edited.data["name"] == "Garáž 7B"
    assert p["client"].delete(org_url(p, f"properties/{created.data['id']}/")).status_code == 204
    # A property with a lease keeps its history.
    response = p["client"].delete(org_url(p, f"properties/{p['lease'].property_id}/"))
    assert response.status_code == 409


def test_tenant_crud_and_protection(pilot):
    p = pilot
    created = p["client"].post(
        org_url(p, "tenants/"), {"name": "Eva Malá", "email": "eva@example.test"}, format="json"
    )
    assert created.status_code == 201
    assert (
        p["client"].post(org_url(p, "tenants/"), {"name": "  "}, format="json").status_code == 400
    )
    assert p["client"].delete(org_url(p, f"tenants/{created.data['id']}/")).status_code == 204
    # A tenant with a lease belongs to the lease history.
    assert p["client"].delete(org_url(p, f"tenants/{p['tenant'].pk}/")).status_code == 409


def test_tenants_are_isolated_per_organization(pilot, outsider):
    c = outsider["client"]
    assert c.get(org_url(pilot, "tenants/")).status_code == 404
    assert c.get(f"/api/orgs/{outsider['org'].pk}/tenants/{pilot['tenant'].pk}/").status_code == 404
    own = f"/api/orgs/{outsider['org'].pk}/properties/{pilot['parking'].pk}/"
    assert c.get(own).status_code == 404
    assert c.delete(own).status_code == 404
    # Another organization's tenant cannot be put on a lease.
    prop = Property.objects.create(organization=outsider["org"], name="Byt 1A")
    response = c.post(
        f"/api/orgs/{outsider['org'].pk}/leases/",
        {"property": prop.pk, "tenants": [pilot["tenant"].pk], "start_date": "2027-01-01"},
        format="json",
    )
    assert response.status_code == 400 and "tenants" in response.data
