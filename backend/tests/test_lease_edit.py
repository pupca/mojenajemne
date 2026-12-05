"""Editing a lease: payment details, start and end, and deleting a lease without history."""

import datetime as dt

from leasing.models import ChargeRule, Lease
from ledger.models import Payment
from ledger.services import generate_charges

from .conftest import lease_url


def rule_ends(lease):
    return sorted(
        (r.item_key, r.valid_from, r.valid_to) for r in ChargeRule.objects.filter(lease=lease)
    )


def test_payment_details_and_due_day(pilot):
    p = pilot
    response = p["client"].patch(
        lease_url(p),
        {"due_day": 20, "variable_symbol": "2026777", "bank_account": "2000145399/0800"},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["due_day"] == 20 and response.data["variable_symbol"] == "2026777"
    response = p["client"].patch(lease_url(p), {"variable_symbol": "VS-1"}, format="json")
    assert response.status_code == 400 and "variable_symbol" in response.data


def test_end_date_moves_the_monthly_items(pilot):
    p = pilot
    lease = p["lease"]
    response = p["client"].patch(lease_url(p), {"end_date": "2027-05-31"}, format="json")
    assert response.status_code == 200
    end = dt.date(2027, 5, 31)
    assert [r[2] for r in rule_ends(lease)] == [end, end]

    # Extending the lease extends the items that ran until its end.
    p["client"].patch(lease_url(p), {"end_date": "2027-12-31"}, format="json")
    assert [r[2] for r in rule_ends(lease)] == [dt.date(2027, 12, 31)] * 2
    p["client"].patch(lease_url(p), {"end_date": None}, format="json")
    assert [r[2] for r in rule_ends(lease)] == [None, None]


def test_end_date_cannot_cut_issued_charges(pilot):
    p = pilot
    lease = p["lease"]
    for month in (6, 7, 8):
        generate_charges(lease, dt.date(2026, month, 1))
    response = p["client"].patch(lease_url(p), {"end_date": "2026-07-15"}, format="json")
    assert response.status_code == 400
    assert "nejdříve 1. 8. 2026" in response.data["end_date"][0]
    assert [r[2] for r in rule_ends(lease)] == [None, None]
    response = p["client"].patch(lease_url(p), {"end_date": "2026-08-31"}, format="json")
    assert response.status_code == 200


def test_start_date_only_without_history(pilot):
    p = pilot
    lease = p["lease"]
    response = p["client"].patch(lease_url(p), {"start_date": "2026-07-01"}, format="json")
    assert response.status_code == 200
    assert [r[1] for r in rule_ends(lease)] == [dt.date(2026, 7, 1)] * 2
    assert response.data["locks"] == {"start": "", "delete": ""}

    Payment.objects.create(
        organization=p["org"], lease=lease, received_on=dt.date(2026, 7, 1), amount=100_00
    )
    response = p["client"].get(lease_url(p))
    assert "platby" in response.data["locks"]["start"]
    response = p["client"].patch(lease_url(p), {"start_date": "2026-08-01"}, format="json")
    assert response.status_code == 400 and "start_date" in response.data
    response = p["client"].patch(lease_url(p), {"property": p["parking"].pk}, format="json")
    assert response.status_code == 400 and "property" in response.data
    # Unchanged values in a full form are fine.
    response = p["client"].patch(
        lease_url(p), {"start_date": "2026-07-01", "due_day": 10}, format="json"
    )
    assert response.status_code == 200


def test_delete_only_without_history(pilot, outsider):
    p = pilot
    lease = p["lease"]
    assert outsider["client"].delete(lease_url(p)).status_code == 404
    generate_charges(lease, dt.date(2026, 6, 1))
    response = p["client"].delete(lease_url(p))
    assert response.status_code == 409 and "konec smlouvy" in response.data["detail"]
    assert Lease.objects.filter(pk=lease.pk).exists()

    fresh = p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/",
        {
            "property": p["parking"].pk,
            "tenants": [p["tenant"].pk],
            "start_date": "2027-01-01",
            "status": "active",
            "initial_rules": [{"kind": "rent", "label": "Nájemné", "amount": 1_500_00}],
        },
        format="json",
    )
    assert fresh.status_code == 201
    url = f"/api/orgs/{p['org'].pk}/leases/{fresh.data['id']}/"
    assert p["client"].delete(url).status_code == 204
    assert not Lease.objects.filter(pk=fresh.data["id"]).exists()
    assert not ChargeRule.objects.filter(lease_id=fresh.data["id"]).exists()


def test_list_skips_locks(pilot):
    p = pilot
    response = p["client"].get(f"/api/orgs/{p['org'].pk}/leases/")
    assert response.status_code == 200 and response.data[0]["locks"] is None
