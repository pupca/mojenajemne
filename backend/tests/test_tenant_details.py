"""Tenant details for the lease contract (#59): optional, identity document only in the detail."""

import pytest

from leasing.models import Tenant


def tenant_url(p, tenant=None):
    return f"/api/orgs/{p['org'].pk}/tenants/{(tenant or p['tenant']).pk}/"


def test_details_are_saved_and_the_document_stays_out_of_lists(pilot):
    p = pilot
    response = p["client"].patch(
        tenant_url(p),
        {
            "birth_date": "1990-04-12",
            "id_kind": "birth_number",
            "id_number": "900412 1234",
            "permanent_address": "Dlouhá 1, 110 00 Praha 1",
            "vat_payer": True,
        },
        format="json",
    )
    assert response.status_code == 200, response.data
    assert response.data["id_number"] == "900412/1234"  # Normalised.
    assert response.data["delivery_address"] == ""  # Empty: the permanent address applies.
    detail = p["client"].get(tenant_url(p)).data
    assert (detail["birth_date"], detail["vat_payer"]) == ("1990-04-12", True)

    listed = p["client"].get(f"/api/orgs/{p['org'].pk}/tenants/").data
    row = next(t for t in listed if t["id"] == str(p["tenant"].pk))
    assert row["permanent_address"] == "Dlouhá 1, 110 00 Praha 1"
    assert not {"birth_date", "id_kind", "id_number"} & set(row)


@pytest.mark.parametrize(
    "data,field",
    [
        ({"id_kind": "birth_number", "id_number": "12/34"}, "id_number"),
        ({"id_kind": "", "id_number": "AB123456"}, "id_kind"),
        ({"id_kind": "id_card", "id_number": "123"}, "id_kind"),
    ],
)
def test_identity_is_checked(pilot, data, field):
    response = pilot["client"].patch(tenant_url(pilot), data, format="json")
    assert response.status_code == 400 and set(response.data) == {field}


def test_a_passport_is_kept_as_written_and_clearing_the_number_clears_the_kind(pilot):
    p = pilot
    response = p["client"].patch(
        tenant_url(p), {"id_kind": "passport", "id_number": " GD123456 "}, format="json"
    )
    assert (response.data["id_kind"], response.data["id_number"]) == ("passport", "GD123456")
    response = p["client"].patch(tenant_url(p), {"id_number": ""}, format="json")
    assert (response.data["id_kind"], response.data["id_number"]) == ("", "")


def test_wizard_saves_the_details_of_every_person(pilot):
    p = pilot
    response = p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/",
        {
            "property": p["parking"].pk,
            "start_date": "2027-01-01",
            "new_tenants": [
                {
                    "name": "Olena Kovalenko",
                    "email": "olena@example.test",
                    "phone": "+380 50 000 0000",
                    "id_kind": "passport",
                    "id_number": "FX000001",
                    "birth_date": "1995-02-03",
                },
                {"name": "Taras Kovalenko", "permanent_address": "Krátká 2, 110 00 Praha 1"},
            ],
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    olena = Tenant.objects.get(name="Olena Kovalenko")
    assert (olena.id_kind, olena.id_number, str(olena.birth_date)) == (
        "passport",
        "FX000001",
        "1995-02-03",
    )
    assert Tenant.objects.get(name="Taras Kovalenko").permanent_address.startswith("Krátká")

    refused = p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/",
        {
            "property": p["parking"].pk,
            "start_date": "2027-01-01",
            "new_tenants": [
                {"name": "A", "email": "a@example.test", "phone": "1"},
                {"name": "B", "id_kind": "birth_number", "id_number": "x"},
            ],
        },
        format="json",
    )
    assert refused.status_code == 400 and "id_number" in refused.data["new_tenants"][1]
