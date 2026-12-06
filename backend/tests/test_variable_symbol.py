"""Unique variable symbol per organization and a generated one (#63)."""

import pytest
from django.db import IntegrityError, transaction

from leasing.models import Lease, Property, Tenant


def leases_url(p):
    return f"/api/orgs/{p['org'].pk}/leases/"


def new_lease(p, vs):
    return p["client"].post(
        leases_url(p),
        {
            "new_property": {"name": f"Byt {vs or 'bez VS'}"},
            "tenant": p["tenant"].pk,
            "start_date": "2027-01-01",
            "variable_symbol": vs,
        },
        format="json",
    )


def test_duplicate_vs_is_refused(pilot, outsider):
    p = pilot
    assert p["lease"].variable_symbol == "2026002"
    refused = new_lease(p, "2026002")
    assert refused.status_code == 400 and "jiná smlouva" in str(refused.data["variable_symbol"])
    # Leading zeros do not make it another symbol: the bank matching ignores them too.
    assert new_lease(p, "002026002").status_code == 400
    created = new_lease(p, "123456")
    assert created.status_code == 201, created.data
    # Editing to another lease's VS is refused; keeping its own is fine.
    url = f"{leases_url(p)}{created.data['id']}/"
    assert p["client"].patch(url, {"variable_symbol": "2026002"}, format="json").status_code == 400
    assert p["client"].patch(url, {"variable_symbol": "123456"}, format="json").status_code == 200
    # Empty is allowed for many.
    assert new_lease(p, "").status_code == 201 and new_lease(p, "").status_code == 201
    # Another organization may use the same VS.
    other = Lease.objects.create(
        organization=outsider["org"],
        property=Property.objects.create(organization=outsider["org"], name="Byt 9"),
        tenant=Tenant.objects.create(organization=outsider["org"], name="Ota Cizí"),
        start_date="2027-01-01",
        variable_symbol="2026002",
    )
    assert other.pk


def test_database_refuses_a_duplicate(pilot):
    p = pilot
    with pytest.raises(IntegrityError), transaction.atomic():
        Lease.objects.create(
            organization=p["org"],
            property=p["parking"],
            tenant=p["tenant"],
            start_date="2027-01-01",
            variable_symbol="02026002",
        )


def test_generated_vs_is_six_digits_and_free(pilot, monkeypatch):
    p = pilot
    url = f"{leases_url(p)}variable-symbol/"
    vs = p["client"].get(url).json()["variable_symbol"]
    assert len(vs) == 6 and vs.isdigit() and vs[0] != "0"
    assert new_lease(p, vs).status_code == 201
    # A taken number is skipped.
    picks = iter([int(vs) - 100_000, 654_321 - 100_000])
    monkeypatch.setattr("leasing.api.leases.secrets.randbelow", lambda n: next(picks))
    assert p["client"].get(url).json()["variable_symbol"] == "654321"


def test_concurrent_duplicate_is_a_field_error(pilot, monkeypatch):
    """When both saves pass the check at once, the database refuses the second one."""
    p = pilot
    monkeypatch.setattr("leasing.api.leases.variable_symbol_taken", lambda *a, **k: False)
    refused = new_lease(p, "2026002")
    assert refused.status_code == 400 and "jiná smlouva" in str(refused.data["variable_symbol"])
    assert Lease.objects.filter(variable_symbol="2026002").count() == 1
