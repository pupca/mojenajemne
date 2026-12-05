"""The reference scenario from mojenajemne-pilot.md, driven through the API."""

import datetime as dt

from leasing.models import ChargeRule

from .conftest import lease_url

KC = 100  # amounts are in haléře


def generate(p, period):
    return p["client"].post(lease_url(p, "charges/generate/"), {"period": period})


def pay(p, day, amount):
    response = p["client"].post(
        f"/api/orgs/{p['org'].pk}/payments/",
        {"lease": p["lease"].pk, "received_on": day, "amount": amount},
    )
    assert response.status_code == 201, response.data
    return response.data


def balance(p, as_of=None, today=None):
    url = lease_url(p, "charges/balance/")
    return p["client"].get(url, {"as_of": as_of} if as_of else {}).data


def amend(p, effective_from, changes):
    response = p["client"].post(
        lease_url(p, "amendments/"),
        {"label": "Dodatek", "effective_from": effective_from, "changes": changes},
        format="json",
    )
    assert response.status_code == 201, response.data
    return response.data["id"]


def test_pilot_scenario(pilot):
    p = pilot

    # 1. Charges for December, twice: one set only.
    first = generate(p, "2026-12")
    assert first.status_code == 201 and first.data["created"] == 2
    again = generate(p, "2026-12")
    assert again.status_code == 200 and again.data["created"] == 0
    dec = balance(p, as_of="2026-12-31")
    assert dec["charged"] == 28_000 * KC
    december = dec["history"][0]
    assert [i["amount"] for i in december["items"]] == [25_000 * KC, 3_000 * KC]
    assert december["due_date"] == dt.date(2026, 11, 15)  # Paid in advance.

    # 2. Partial payment on 10 December.
    pay(p, "2026-12-10", 20_000 * KC)
    dec = balance(p, as_of="2026-12-31")
    assert dec["outstanding"] == 8_000 * KC
    assert dec["history"][0]["status"] == "partially_paid_overdue"

    # 3. The rest arrives on 3 January.
    pay(p, "2027-01-03", 8_000 * KC)
    assert balance(p, as_of="2026-12-31")["outstanding"] == 8_000 * KC
    assert balance(p, as_of="2027-01-03")["outstanding"] == 0
    income = (
        p["client"]
        .get(f"/api/orgs/{p['org'].pk}/income/", {"from": "2026-12", "to": "2027-01"})
        .data
    )
    assert [(r["month"], r["received"]) for r in income] == [
        (dt.date(2026, 12, 1), 20_000 * KC),
        (dt.date(2027, 1, 1), 8_000 * KC),
    ]

    # 4. Parking G12 for February and March.
    amendment = amend(
        p,
        "2027-02-01",
        [
            {
                "kind": "add_item",
                "item_key": "parking-g12",
                "charge_kind": "extra_rent",
                "label": "Stání G12",
                "property": p["parking"].pk,
                "amount": 1_500 * KC,
                "valid_to": "2027-03-31",
            }
        ],
    )
    preview = p["client"].get(lease_url(p, f"amendments/{amendment}/preview/")).data
    assert preview["monthly_total_before"] == 28_000 * KC
    assert preview["monthly_total_after"] == 29_500 * KC
    assert p["client"].post(lease_url(p, f"amendments/{amendment}/confirm/")).status_code == 200
    # Confirming again changes nothing.
    assert p["client"].post(lease_url(p, f"amendments/{amendment}/confirm/")).status_code == 200
    assert ChargeRule.objects.filter(item_key="parking-g12").count() == 1

    for month in ["2027-01", "2027-02", "2027-03", "2027-04"]:
        generate(p, month)
    totals = {row["period"]: row["charged"] for row in balance(p)["history"]}
    assert totals[dt.date(2027, 1, 1)] == 28_000 * KC
    assert totals[dt.date(2027, 2, 1)] == 29_500 * KC
    assert totals[dt.date(2027, 3, 1)] == 29_500 * KC
    assert totals[dt.date(2027, 4, 1)] == 28_000 * KC

    # 5. Rent goes up to 26 000 Kč from May.
    raise_ = amend(
        p, "2027-05-01", [{"kind": "set_amount", "item_key": "rent", "amount": 26_000 * KC}]
    )
    assert p["client"].post(lease_url(p, f"amendments/{raise_}/confirm/")).status_code == 200
    generate(p, "2027-05")
    totals = {row["period"]: row["charged"] for row in balance(p)["history"]}
    assert totals[dt.date(2027, 5, 1)] == 29_000 * KC
    assert totals[dt.date(2027, 4, 1)] == 28_000 * KC  # earlier charges untouched


def test_amendment_cannot_silently_change_issued_charges(pilot):
    p = pilot
    generate(p, "2026-12")
    amendment = amend(
        p, "2026-12-01", [{"kind": "set_amount", "item_key": "rent", "amount": 26_000 * KC}]
    )
    preview = p["client"].get(lease_url(p, f"amendments/{amendment}/preview/")).data
    assert len(preview["affected_issued_charges"]) == 1
    response = p["client"].post(lease_url(p, f"amendments/{amendment}/confirm/"))
    assert response.status_code == 409


def test_cancelled_payment_restores_balance(pilot):
    p = pilot
    generate(p, "2026-12")
    payment = pay(p, "2026-12-10", 20_000 * KC)
    url = f"/api/orgs/{p['org'].pk}/payments/{payment['id']}/cancel/"
    assert p["client"].post(url, {}).status_code == 409  # reason required
    assert p["client"].post(url, {"reason": "Chybně zadaná částka"}).status_code == 200
    assert balance(p, as_of="2026-12-31")["outstanding"] == 28_000 * KC
    assert p["client"].post(url, {"reason": "znovu"}).status_code == 409


def test_overpayment_is_credit(pilot):
    p = pilot
    generate(p, "2026-12")
    pay(p, "2026-12-10", 30_000 * KC)
    data = balance(p, as_of="2026-12-31")
    assert data["outstanding"] == 0 and data["credit"] == 2_000 * KC


def test_opening_balance_and_custom_charge(pilot):
    """Migration from manual records: December debt carried over as an opening balance."""
    p = pilot
    response = p["client"].post(
        lease_url(p, "charges/"),
        {
            "kind": "opening_balance",
            "label": "Počáteční dluh k 1. 1. 2027",
            "due_date": "2027-01-01",
            "amount": 8_000 * KC,
            "note": "Ruční evidence, výpis 12/2026",
        },
    )
    assert response.status_code == 201, response.data
    pay(p, "2027-01-03", 8_000 * KC)
    assert balance(p, as_of="2027-01-03")["outstanding"] == 0
    # Generated kinds cannot be created by hand.
    response = p["client"].post(
        lease_url(p, "charges/"),
        {"kind": "rent", "label": "x", "due_date": "2027-01-01", "amount": 1},
    )
    assert response.status_code == 400


def test_deposit_is_not_part_of_balance(pilot):
    p = pilot
    generate(p, "2026-12")
    response = p["client"].post(
        lease_url(p, "deposits/"), {"amount": 50_000 * KC, "received_on": "2026-06-01"}
    )
    assert response.status_code == 201
    data = balance(p, as_of="2026-12-31")
    assert data["charged"] == 28_000 * KC
    assert data["deposits"][0]["status"] == "received"


def test_qr_payment_for_outstanding_amount(pilot):
    p = pilot
    generate(p, "2026-12")
    pay(p, "2026-12-10", 20_000 * KC)
    data = balance(p)
    assert data["qr_payment"] == (
        "SPA*1.0*ACC:CZ6508000000192000145399*AM:8000.00*CC:CZK*MSG:Najem Byt 2B*X-VS:2026002"
    )
