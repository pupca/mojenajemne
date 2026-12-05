"""Tenants as people, unit history and occupancy (Nemovitosti / Nájemníci in the app)."""

import datetime as dt

from django.utils import timezone

from leasing.models import Lease, Tenant, Unit

KC = 100


def org_url(p, suffix=""):
    return f"/api/orgs/{p['org'].pk}/{suffix}"


def test_lease_needs_a_tenant(pilot):
    p = pilot
    response = p["client"].post(
        org_url(p, "leases/"), {"unit": p["parking"].pk, "start_date": "2027-01-01"}, format="json"
    )
    assert response.status_code == 400
    assert "tenants" in response.data


def test_lease_with_existing_and_new_cotenant(pilot):
    p = pilot
    response = p["client"].post(
        org_url(p, "leases/"),
        {
            "unit": p["parking"].pk,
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
    assert [lease["unit_label"] for lease in jana["leases"]] == ["Byt 2B"]
    assert jana["leases"][0]["current"] is True
    assert rows["Bez smlouvy"]["leases"] == [] and rows["Bez smlouvy"]["outstanding"] == 0

    detail = p["client"].get(org_url(p, f"tenants/{p['tenant'].pk}/")).data
    assert detail["outstanding"] == 8_000 * KC


def test_unit_history_and_occupancy(pilot):
    p = pilot
    flat = p["lease"].unit
    former = Lease.objects.create(
        organization=p["org"],
        unit=flat,
        start_date=dt.date(2024, 3, 1),
        end_date=dt.date(2025, 12, 31),
        status=Lease.Status.ENDED,
    )
    former.tenants.add(Tenant.objects.create(organization=p["org"], name="Tomáš Beneš"))

    detail = p["client"].get(org_url(p, f"units/{flat.pk}/")).data
    assert detail["occupancy"] == "occupied"
    assert detail["current_lease"]["tenant_names"] == "Jana Nováková"
    assert [lease["tenant_names"] for lease in detail["leases"]] == ["Jana Nováková", "Tomáš Beneš"]

    units = {u["label"]: u for u in p["client"].get(org_url(p, "units/")).data}
    assert (
        units["Stání G12"]["occupancy"] == "vacant" and units["Stání G12"]["current_lease"] is None
    )
    filtered = p["client"].get(org_url(p, f"units/?property={flat.property_id}")).data
    assert len(filtered) == 2

    house = p["client"].get(org_url(p, "properties/")).data[0]
    assert (house["unit_count"], house["occupied_count"], house["vacant_count"]) == (2, 1, 1)


def test_ended_or_future_lease_leaves_unit_vacant(pilot):
    p = pilot
    lease = p["lease"]
    lease.start_date = timezone.localdate() + dt.timedelta(days=30)
    lease.save()
    assert p["client"].get(org_url(p, f"units/{lease.unit_id}/")).data["occupancy"] == "vacant"
    Unit.objects.filter(pk=lease.unit_id).update(status=Unit.Status.INACTIVE)
    assert p["client"].get(org_url(p, f"units/{lease.unit_id}/")).data["occupancy"] == "inactive"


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
    # A tenant with a lease belongs to the unit history.
    assert p["client"].delete(org_url(p, f"tenants/{p['tenant'].pk}/")).status_code == 409


def test_tenants_are_isolated_per_organization(pilot, outsider):
    c = outsider["client"]
    assert c.get(org_url(pilot, "tenants/")).status_code == 404
    assert c.get(f"/api/orgs/{outsider['org'].pk}/tenants/{pilot['tenant'].pk}/").status_code == 404
    assert c.get(f"/api/orgs/{outsider['org'].pk}/units/{pilot['parking'].pk}/").status_code == 404
    # Another organization's tenant cannot be put on a lease.
    unit = Unit.objects.create(
        organization=outsider["org"],
        property=pilot["parking"].property.__class__.objects.create(
            organization=outsider["org"], name="Na Kopci 3"
        ),
        label="Byt 1A",
    )
    response = c.post(
        f"/api/orgs/{outsider['org'].pk}/leases/",
        {"unit": unit.pk, "tenants": [pilot["tenant"].pk], "start_date": "2027-01-01"},
        format="json",
    )
    assert response.status_code == 400 and "tenants" in response.data
