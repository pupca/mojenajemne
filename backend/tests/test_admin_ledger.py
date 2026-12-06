"""Administrace → předpisy a platby smlouvy (#122); the balance is recomputed on PostgreSQL."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.test import APIClient

from administration.models import AuditEntry
from banking.models import BankTransaction
from ledger import services as ledger
from ledger.models import Charge, Payment


@pytest.fixture
def admin(db):
    user = get_user_model().objects.create_superuser("root@platform.test", "root@platform.test")
    client = APIClient()
    client.force_authenticate(user)
    return client


def base(p, part):
    return f"/api/admin/organizations/{p['org'].pk}/leases/{p['lease'].pk}/{part}/"


def details(action):
    return list(
        AuditEntry.objects.filter(action=action)
        .order_by("created_at")
        .values_list("detail", flat=True)
    )


def test_only_a_superadmin_and_only_the_organizations_lease(pilot, outsider, admin):
    assert pilot["client"].get(base(pilot, "charges")).status_code == 404
    assert pilot["client"].get(base(pilot, "payments")).status_code == 404
    foreign = f"/api/admin/organizations/{outsider['org'].pk}/leases/{pilot['lease'].pk}/charges/"
    assert admin.get(foreign).status_code == 404


def test_charges_edit_delete_add_and_the_balance(pilot, admin):
    url = base(pilot, "charges")
    generated = admin.post(f"{url}generate/", {"period": "2026-06"}, format="json")
    assert generated.status_code == 200 and generated.data["created"] == 2
    assert generated.data["balance"]["charged"] == 28_000_00
    # Repeating is safe.
    assert admin.post(f"{url}generate/", {"period": "2026-06"}, format="json").data["created"] == 0

    rent = Charge.objects.get(lease=pilot["lease"], rule__item_key="rent")
    edited = admin.patch(
        f"{url}{rent.pk}/", {"amount": 24_000_00, "due_date": "2026-06-20"}, format="json"
    )
    assert edited.status_code == 200, edited.data
    assert edited.data["balance"]["charged"] == 27_000_00
    assert admin.patch(f"{url}{rent.pk}/", {"amount": 0}, format="json").status_code == 400
    assert (
        admin.patch(f"{url}{rent.pk}/", {"period": "2026-07-01"}, format="json").status_code == 400
    )

    added = admin.post(
        url,
        {
            "kind": "one_off",
            "label": "Oprava kohoutku",
            "due_date": "2026-06-30",
            "amount": 1_200_00,
        },
        format="json",
    )
    assert added.status_code == 201 and added.data["balance"]["charged"] == 28_200_00
    deleted = admin.delete(f"{url}{rent.pk}/")
    assert deleted.status_code == 200 and deleted.data["balance"]["charged"] == 4_200_00
    assert ledger.lease_balance(pilot["lease"])["charged"] == 4_200_00
    assert len(admin.get(url).data["charges"]) == 2

    texts = details(AuditEntry.Action.CHANGE_CHARGE)
    assert len(texts) == 4
    assert "Nájemné 25 000,00 Kč splatný" in texts[1] and "→ Nájemné 24 000,00 Kč" in texts[1]
    assert "nový předpis Oprava kohoutku 1 200,00 Kč" in texts[2]
    assert "smazaný předpis Nájemné 24 000,00 Kč" in texts[3]
    assert not mail.outbox  # A data fix: nothing goes to the tenant.


def test_payments_edit_cancel_restore_delete(pilot, admin):
    url = base(pilot, "payments")
    ledger.generate_charges(pilot["lease"], dt.date(2026, 6, 1))
    created = admin.post(url, {"received_on": "2026-06-10", "amount": 28_000_00}, format="json")
    assert created.status_code == 201 and created.data["balance"]["balance"] == 0
    pid = created.data["id"]

    edited = admin.patch(f"{url}{pid}/", {"amount": 27_000_00, "note": "Oprava"}, format="json")
    assert edited.status_code == 200 and edited.data["balance"]["balance"] == 1_000_00

    assert admin.post(f"{url}{pid}/cancel/", {"reason": " "}, format="json").status_code == 400
    cancelled = admin.post(f"{url}{pid}/cancel/", {"reason": "Duplicitní"}, format="json")
    assert cancelled.status_code == 200 and cancelled.data["balance"]["balance"] == 28_000_00
    restored = admin.post(f"{url}{pid}/restore/")
    assert restored.status_code == 200 and restored.data["cancelled_at"] is None
    assert restored.data["balance"]["balance"] == 1_000_00
    assert admin.post(f"{url}{pid}/restore/").status_code == 409

    deleted = admin.delete(f"{url}{pid}/")
    assert deleted.status_code == 200 and deleted.data["balance"]["balance"] == 28_000_00
    assert not Payment.objects.filter(pk=pid).exists()
    texts = details(AuditEntry.Action.CHANGE_PAYMENT)
    assert [t.split(": ", 1)[1].split(" ")[0] for t in texts] == [
        "nová",
        "platba",
        "storno",
        "zrušené",
        "smazaná",
    ]
    assert not mail.outbox


def test_bank_payment_keeps_its_amount_and_its_notice_goes_back(pilot, admin):
    url = base(pilot, "payments")
    payment = Payment.objects.create(
        organization=pilot["org"],
        lease=pilot["lease"],
        source="bank",
        received_on=dt.date(2026, 6, 10),
        amount=28_000_00,
    )
    tx = BankTransaction.objects.create(
        organization=pilot["org"],
        source="email",
        source_key="x",
        bank="airbank",
        direction="in",
        amount=28_000_00,
        booked_on=dt.date(2026, 6, 10),
        own_account="19-2000145399/0800",
        raw="syntetické avízo",
        status="matched",
        payment=payment,
    )
    rows = admin.get(url).data["payments"]
    assert rows[0]["from_bank"] is True
    assert admin.patch(f"{url}{payment.pk}/", {"amount": 1}, format="json").status_code == 400
    assert (
        admin.patch(f"{url}{payment.pk}/", {"received_on": "2026-06-11"}, format="json").status_code
        == 200
    )
    # A cancelled bank payment cannot be restored: its notice is back in the queue.
    admin.post(f"{url}{payment.pk}/cancel/", {"reason": "Jiná smlouva"}, format="json")
    tx.refresh_from_db()
    assert (tx.status, tx.payment_id) == ("review", None)
    assert admin.post(f"{url}{payment.pk}/restore/").status_code == 409

    # Deleting a matched one returns its notice as well.
    other = Payment.objects.create(
        organization=pilot["org"],
        lease=pilot["lease"],
        source="bank",
        received_on=dt.date(2026, 7, 10),
        amount=28_000_00,
    )
    tx.status, tx.payment = "matched", other
    tx.save()
    assert admin.delete(f"{url}{other.pk}/").status_code == 200
    tx.refresh_from_db()
    assert (tx.status, tx.payment_id) == ("review", None)
    assert "smazána v administraci" in tx.reason
