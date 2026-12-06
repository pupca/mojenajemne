"""Administrace → smlouvy organizace (#121): a separate, more liberal admin API."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from administration.models import AuditEntry
from banking.models import BankTransaction
from leasing.models import ChargeRule, Lease, Property
from ledger import services as ledger
from ledger.models import Charge, Deposit, Payment
from organizations.models import Organization


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return client


def url(p, suffix=""):
    return f"/api/admin/organizations/{p['org'].pk}/leases/{suffix}"


def detail(p, suffix=""):
    return url(p, f"{p['lease'].pk}/{suffix}")


def with_history(p):
    """Charges for June and July, a bank payment, a manual payment and a received deposit."""
    lease = p["lease"]
    for month in (6, 7):
        ledger.generate_charges(lease, dt.date(2026, month, 1))
    bank = Payment.objects.create(
        organization=p["org"], lease=lease, received_on=dt.date(2026, 6, 10), amount=28_000_00
    )
    Payment.objects.create(
        organization=p["org"], lease=lease, received_on=dt.date(2026, 7, 10), amount=1_000_00
    )
    deposit = Deposit.objects.create(
        organization=p["org"], lease=lease, amount=50_000_00, received_on=dt.date(2026, 6, 1)
    )
    common = dict(
        organization=p["org"],
        source="email",
        bank="airbank",
        direction="in",
        booked_on=dt.date(2026, 6, 10),
        own_account="19-2000145399/0800",
        raw="syntetické avízo",
        status="matched",
    )
    tx_payment = BankTransaction.objects.create(
        source_key="a", amount=28_000_00, payment=bank, **common
    )
    tx_deposit = BankTransaction.objects.create(
        source_key="b", amount=50_000_00, deposit=deposit, **common
    )
    return tx_payment, tx_deposit


def test_only_a_superadmin_and_suspended_orgs_too(pilot, admin):
    assert pilot["client"].get(url(pilot)).status_code == 404
    assert pilot["client"].patch(detail(pilot), {"due_day": 1}).status_code == 404
    Organization.objects.filter(pk=pilot["org"].pk).update(suspended_at=dt.datetime.now(dt.UTC))
    rows = admin.get(url(pilot)).data
    assert [r["property_name"] for r in rows] == ["Byt 2B"]
    data = admin.get(detail(pilot)).data
    assert data["organization"]["name"] == "Pilot"
    assert {p["name"] for p in data["properties"]} == {"Byt 2B", "Stání G12"}


def test_organizations_stay_isolated(pilot, outsider, admin):
    other = f"/api/admin/organizations/{outsider['org'].pk}/leases/{pilot['lease'].pk}/"
    assert admin.get(other).status_code == 404
    assert admin.delete(other).status_code == 404
    assert admin.get(f"{other}rules/").status_code == 404
    # A property of another organization cannot be attached.
    foreign = Property.objects.create(organization=outsider["org"], name="Cizí", address="X")
    response = admin.patch(detail(pilot), {"property": str(foreign.pk)}, format="json")
    assert response.status_code == 400


def test_edit_with_history_start_and_status(pilot, admin):
    with_history(pilot)
    # The app refuses: charges exist.
    app = f"/api/orgs/{pilot['org'].pk}/leases/{pilot['lease'].pk}/"
    assert pilot["client"].patch(app, {"start_date": "2026-05-01"}).status_code == 400

    response = admin.patch(
        detail(pilot),
        {"start_date": "2026-05-01", "status": "ended", "end_date": "2026-06-30"},
        format="json",
    )
    assert response.status_code == 200, response.data
    lease = Lease.objects.get(pk=pilot["lease"].pk)
    assert (lease.start_date, lease.end_date, lease.status) == (
        dt.date(2026, 5, 1),
        dt.date(2026, 6, 30),
        "ended",
    )
    # The items follow the lease.
    assert set(lease.charge_rules.values_list("valid_from", "valid_to")) == {
        (dt.date(2026, 5, 1), dt.date(2026, 6, 30))
    }
    entry = AuditEntry.objects.get(action=AuditEntry.Action.UPDATE_LEASE)
    assert entry.organization_id == pilot["org"].pk
    assert "začátek 1. 6. 2026 → 1. 5. 2026" in entry.detail
    assert "stav Aktivní → Ukončená" in entry.detail


def test_consistency_checks_stay(pilot, admin):
    other = Lease.objects.create(
        organization=pilot["org"],
        property=pilot["parking"],
        tenant=pilot["tenant"],
        start_date=dt.date(2026, 6, 1),
        variable_symbol="777",
    )
    errors = [
        ({"variable_symbol": "12a"}, "variable_symbol"),
        ({"variable_symbol": "0777"}, "variable_symbol"),
        ({"due_day": 32}, "due_day"),
        ({"end_date": "2026-01-01"}, "end_date"),
        ({"property": str(pilot["parking"].pk)}, "start_date"),  # Overlaps the parking lease.
    ]
    for data, field in errors:
        response = admin.patch(detail(pilot), data, format="json")
        assert response.status_code == 400 and field in response.data, (data, response.data)
    assert other.pk and not AuditEntry.objects.exists()


def test_start_a_draft(pilot, admin):
    Lease.objects.filter(pk=pilot["lease"].pk).update(status="draft")
    response = admin.post(detail(pilot, "start/"), {"past": False}, format="json")
    assert response.status_code == 200 and response.data["status"] == "active"
    assert Charge.objects.filter(lease=pilot["lease"]).exists()
    assert admin.post(detail(pilot, "start/")).status_code == 409
    assert AuditEntry.objects.filter(action=AuditEntry.Action.START_LEASE).count() == 1


@pytest.mark.django_db(transaction=True)
def test_delete_with_history_returns_notices_to_the_queue(pilot, admin):
    tx_payment, tx_deposit = with_history(pilot)
    # A second lease keeps its balance.
    keep = Lease.objects.create(
        organization=pilot["org"],
        property=pilot["parking"],
        tenant=pilot["tenant"],
        start_date=dt.date(2026, 6, 1),
        status="active",
    )
    Payment.objects.create(
        organization=pilot["org"], lease=keep, received_on=dt.date(2026, 6, 2), amount=500_00
    )
    before = ledger.lease_balance(keep)["balance"]

    history = admin.get(detail(pilot)).data["history"]
    assert history["charges"] == 4 and history["payments"] == 2 and history["deposits"] == 1
    assert history["bank_payments"] == 1

    assert admin.delete(detail(pilot)).status_code == 204
    assert not Lease.objects.filter(pk=pilot["lease"].pk).exists()
    assert not Charge.objects.filter(lease_id=pilot["lease"].pk).exists()
    assert not ChargeRule.objects.filter(lease_id=pilot["lease"].pk).exists()
    for tx in (tx_payment, tx_deposit):
        tx.refresh_from_db()
        assert (tx.status, tx.payment_id, tx.deposit_id) == ("review", None, None)
        assert "byla smazána v administraci" in tx.reason
    assert ledger.lease_balance(keep)["balance"] == before
    entry = AuditEntry.objects.get(action=AuditEntry.Action.DELETE_LEASE)
    assert "Byt 2B" in entry.detail and "předpisy 4" in entry.detail and "platby 2" in entry.detail


def test_items_add_edit_delete(pilot, admin):
    rules = detail(pilot, "rules/")
    rent = ChargeRule.objects.get(lease=pilot["lease"], item_key="rent")

    created = admin.post(
        rules,
        {
            "kind": "advance",
            "label": "Záloha na vodu",
            "amount": 500_00,
            "valid_from": "2026-08-01",
        },
        format="json",
    )
    assert created.status_code == 201, created.data
    assert created.data["item_key"] == "zaloha-na-vodu"
    # The same item twice in the same time.
    again = admin.post(
        rules,
        {
            "item_key": "rent",
            "kind": "rent",
            "label": "Nájemné",
            "amount": 1,
            "valid_from": "2026-07-01",
        },
        format="json",
    )
    assert again.status_code == 400 and "valid_from" in again.data

    edited = admin.patch(f"{rules}{rent.pk}/", {"amount": 26_000_00}, format="json")
    assert edited.status_code == 200 and edited.data["amount"] == 26_000_00
    bad = admin.patch(f"{rules}{rent.pk}/", {"valid_to": "2026-01-01"}, format="json")
    assert bad.status_code == 400

    # Issued charges keep the item: it can only end.
    ledger.generate_charges(pilot["lease"], dt.date(2026, 6, 1))
    assert admin.delete(f"{rules}{rent.pk}/").status_code == 409
    assert admin.delete(f"{rules}{created.data['id']}/").status_code == 204
    details = list(
        AuditEntry.objects.filter(action=AuditEntry.Action.CHANGE_LEASE_ITEM)
        .order_by("created_at")
        .values_list("detail", flat=True)
    )
    assert len(details) == 3
    assert "nová položka Záloha na vodu 500,00 Kč" in details[0]
    assert "Nájemné 25 000,00 Kč od 1. 6. 2026 → Nájemné 26 000,00 Kč" in details[1]
    assert "smazaná položka Záloha na vodu" in details[2]
