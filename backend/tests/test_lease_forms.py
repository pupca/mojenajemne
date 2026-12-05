"""Creating a lease and an amendment the way the frontend forms do it."""

import datetime as dt

import pytest

from leasing.models import Amendment, ChargeRule, Lease, Property, Unit

from .conftest import lease_url

KC = 100

RULES = [
    {"item_key": "rent", "kind": "rent", "label": "Nájemné", "amount": 25_000 * KC},
    {
        "item_key": "advance-services",
        "kind": "advance",
        "label": "Zálohy na služby",
        "amount": 3_000 * KC,
    },
]


def leases_url(p):
    return f"/api/orgs/{p['org'].pk}/leases/"


def new_lease(**overrides):
    data = {
        "new_unit": {
            "property_name": "Nová 5",
            "property_address": "Nová 5, Praha",
            "label": "Byt 3C",
            "kind": "flat",
        },
        "new_tenants": [{"name": "Petr Svoboda", "email": "petr@example.test"}],
        "start_date": "2027-01-01",
        "status": "active",
        "due_day": 10,
        "variable_symbol": "2027001",
        "bank_account": "19-2000145399/0800",
        "initial_rules": RULES,
    }
    data.update(overrides)
    return data


def test_create_lease_with_new_unit_and_rules(pilot):
    p = pilot
    response = p["client"].post(leases_url(p), new_lease(), format="json")
    assert response.status_code == 201, response.data
    lease = Lease.objects.get(pk=response.data["id"])
    assert lease.unit.label == "Byt 3C" and lease.unit.property.name == "Nová 5"
    assert lease.unit.status == Unit.Status.RENTED
    rules = {r.item_key: r for r in lease.charge_rules.all()}
    assert set(rules) == {"rent", "advance-services"}
    assert all(r.valid_from == dt.date(2027, 1, 1) for r in rules.values())

    generated = p["client"].post(
        f"{leases_url(p)}{lease.pk}/charges/generate/", {"period": "2027-01"}
    )
    assert generated.status_code == 201 and generated.data["created"] == 2
    data = p["client"].get(f"{leases_url(p)}{lease.pk}/charges/balance/").data
    assert data["charged"] == 28_000 * KC


def test_create_lease_for_existing_unit_and_property(pilot):
    p = pilot
    house = p["lease"].unit.property
    response = p["client"].post(
        leases_url(p),
        new_lease(new_unit={"property": house.pk, "label": "Byt 4D"}, initial_rules=[]),
        format="json",
    )
    assert response.status_code == 201, response.data
    assert Unit.objects.get(label="Byt 4D").property == house

    response = p["client"].post(
        leases_url(p),
        {"unit": p["parking"].pk, "tenants": [p["tenant"].pk], "start_date": "2027-02-01"},
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.data["status"] == "draft"


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"variable_symbol": "12A"}, "variable_symbol"),
        ({"due_day": 0}, "due_day"),
        ({"due_day": 32}, "due_day"),
        ({"end_date": "2026-12-31"}, "end_date"),
        ({"new_unit": None}, "unit"),
        ({"new_unit": {"label": "Byt X"}}, "new_unit"),
        ({"initial_rules": [{"kind": "rent", "label": "Nájemné", "amount": 0}]}, "initial_rules"),
    ],
)
def test_lease_validation(pilot, overrides, field):
    p = pilot
    data = {k: v for k, v in new_lease(**overrides).items() if v is not None}
    before = (Property.objects.count(), Unit.objects.count(), Lease.objects.count())
    response = p["client"].post(leases_url(p), data, format="json")
    assert response.status_code == 400
    assert field in response.data, response.data
    assert (Property.objects.count(), Unit.objects.count(), Lease.objects.count()) == before


def test_duplicate_rule_keys_get_unique_keys(pilot):
    p = pilot
    rules = [
        {"kind": "advance", "label": "Záloha voda", "amount": 800 * KC},
        {"kind": "advance", "label": "Záloha teplo", "amount": 1_200 * KC},
        {"item_key": "rent", "kind": "rent", "label": "Nájemné", "amount": 20_000 * KC},
        {"item_key": "rent", "kind": "rent", "label": "Nájemné 2", "amount": 1 * KC},
    ]
    response = p["client"].post(leases_url(p), new_lease(initial_rules=rules), format="json")
    assert response.status_code == 201, response.data
    keys = sorted(
        ChargeRule.objects.filter(lease_id=response.data["id"]).values_list("item_key", flat=True)
    )
    assert keys == ["rent", "rent-2", "zaloha-teplo", "zaloha-voda"]


def test_cannot_create_lease_in_foreign_property(pilot, outsider):
    c = outsider["client"]
    response = c.post(
        f"/api/orgs/{outsider['org'].pk}/leases/",
        new_lease(new_unit={"property": pilot["lease"].unit.property_id, "label": "Byt Z"}),
        format="json",
    )
    assert response.status_code == 400
    assert not Unit.objects.filter(label="Byt Z").exists()


def amendments_url(p, suffix=""):
    return lease_url(p, f"amendments/{suffix}")


def test_amendment_validation(pilot):
    p = pilot
    base = {"label": "Dodatek 1", "effective_from": "2027-02-01"}
    response = p["client"].post(amendments_url(p), {**base, "changes": []}, format="json")
    assert response.status_code == 400 and "changes" in response.data
    response = p["client"].post(
        amendments_url(p),
        {**base, "changes": [{"kind": "set_amount", "amount": 26_000 * KC}]},
        format="json",
    )
    assert response.status_code == 400
    response = p["client"].post(
        amendments_url(p),
        {**base, "changes": [{"kind": "add_item", "amount": 1_500 * KC}]},
        format="json",
    )
    assert response.status_code == 400
    assert not Amendment.objects.exists()


def test_amendment_add_item_without_key(pilot):
    p = pilot
    response = p["client"].post(
        amendments_url(p),
        {
            "label": "Dodatek – stání",
            "signed_on": "2027-01-20",
            "effective_from": "2027-02-01",
            "changes": [
                {
                    "kind": "add_item",
                    "label": "Stání G12",
                    "unit": p["parking"].pk,
                    "amount": 1_500 * KC,
                    "valid_to": "2027-03-31",
                }
            ],
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    change = response.data["changes"][0]
    assert change["item_key"] == "stani-g12" and change["charge_kind"] == "unit_rent"
    confirm = p["client"].post(amendments_url(p, f"{response.data['id']}/confirm/"))
    assert confirm.status_code == 200
    rule = ChargeRule.objects.get(item_key="stani-g12")
    assert (rule.valid_from, rule.valid_to) == (dt.date(2027, 2, 1), dt.date(2027, 3, 31))


def test_only_draft_amendment_can_be_deleted(pilot, outsider):
    p = pilot
    change = [{"kind": "set_amount", "item_key": "rent", "amount": 26_000 * KC}]
    draft = (
        p["client"]
        .post(
            amendments_url(p),
            {"label": "Koncept", "effective_from": "2027-05-01", "changes": change},
            format="json",
        )
        .data["id"]
    )
    assert outsider["client"].delete(amendments_url(p, f"{draft}/")).status_code == 404
    assert p["client"].delete(amendments_url(p, f"{draft}/")).status_code == 204
    assert not Amendment.objects.filter(pk=draft).exists()

    confirmed = (
        p["client"]
        .post(
            amendments_url(p),
            {"label": "Zvýšení", "effective_from": "2027-05-01", "changes": change},
            format="json",
        )
        .data["id"]
    )
    p["client"].post(amendments_url(p, f"{confirmed}/confirm/"))
    response = p["client"].delete(amendments_url(p, f"{confirmed}/"))
    assert response.status_code == 409
    assert Amendment.objects.filter(pk=confirmed).exists()
