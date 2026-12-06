"""Přehled: month numbers and the worklist on the manager's home screen."""

import datetime as dt

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

from leasing.models import Amendment, Lease, LeaseDocument, Property, Tenant
from ledger.models import Payment
from ledger.overview import overview
from ledger.services import generate_charges
from signing import services as signing

from .portal_helpers import synthetic_pdf

KC = 100
TODAY = dt.date(2026, 12, 5)


def pay(p, day, amount):
    Payment.objects.create(organization=p["org"], lease=p["lease"], received_on=day, amount=amount)


def kinds(data):
    return [(item["kind"], item["property_name"]) for item in data["worklist"]]


def test_month_numbers_and_worklist_order(pilot):
    p = pilot
    for month in range(6, 12):  # June to November 2026, 28 000 Kč each.
        generate_charges(p["lease"], dt.date(2026, month, 1))
    pay(p, dt.date(2026, 10, 10), 140_000 * KC)  # June to October.
    pay(p, dt.date(2026, 11, 20), 20_000 * KC)  # Part of November.

    data = overview(p["org"].pk, dt.date(2026, 11, 1), TODAY)
    # November's cash would be the December rent (due 15 November), which is not issued: it is
    # flagged as missing, not counted as expected.
    assert (data["expected"], data["missing"], data["received"]) == (0, 28_000 * KC, 20_000 * KC)
    assert (data["overdue"], data["overdue_leases"]) == (8_000 * KC, 1)
    assert (data["active_leases"], data["properties"], data["occupied"], data["vacant"]) == (
        1,
        2,
        1,
        1,
    )
    # Overdue debt first, then the missing December charges, then the vacant parking space.
    assert kinds(data) == [
        ("overdue", "Byt 2B"),
        ("no_charges", "Byt 2B"),
        ("vacant", "Stání G12"),
    ]
    overdue = data["worklist"][0]
    # The rest of November, due in advance on 15 October.
    assert (overdue["amount"], overdue["date"], overdue["days"]) == (
        8_000 * KC,
        dt.date(2026, 10, 15),
        51,
    )
    assert overdue["lease"] == p["lease"].pk
    assert overdue["tenant"] == {"id": p["tenant"].pk, "name": "Jana Nováková"}
    assert [row["amount"] for row in data["recent_payments"]] == [20_000 * KC, 140_000 * KC]

    # December's cash is the January rent (due 15 December). Not issued yet: nothing is
    # expected, the missing charge is flagged instead of being counted.
    december = overview(p["org"].pk, dt.date(2026, 12, 1), TODAY)
    assert (december["expected"], december["missing"], december["missing_leases"]) == (
        0,
        28_000 * KC,
        1,
    )

    # December and January issued, everything up to December paid: January is due next.
    generate_charges(p["lease"], dt.date(2026, 12, 1))
    generate_charges(p["lease"], dt.date(2027, 1, 1))
    pay(p, dt.date(2026, 12, 1), 36_000 * KC)
    data = overview(p["org"].pk, dt.date(2026, 12, 1), TODAY)
    assert kinds(data) == [("due", "Byt 2B"), ("vacant", "Stání G12")]
    assert (data["worklist"][0]["amount"], data["worklist"][0]["date"]) == (
        28_000 * KC,
        dt.date(2026, 12, 15),
    )
    assert (data["expected"], data["missing"], data["received"], data["overdue"]) == (
        28_000 * KC,
        0,
        36_000 * KC,
        0,
    )


def test_upcoming_events_and_ignored_drafts(pilot):
    p = pilot
    generate_charges(p["lease"], dt.date(2026, 12, 1))
    generate_charges(p["lease"], dt.date(2027, 1, 1))
    lease = p["lease"]
    pay(p, dt.date(2026, 11, 10), 28_000 * KC)  # December, paid in advance.
    lease.end_date = dt.date(2027, 1, 31)
    lease.save()
    Amendment.objects.create(
        organization=p["org"],
        lease=lease,
        label="Dodatek č. 1",
        effective_from=dt.date(2027, 1, 1),
        status=Amendment.Status.CONFIRMED,
    )
    Lease.objects.create(
        organization=p["org"],
        property=p["parking"],
        tenant=p["tenant"],
        start_date=dt.date(2026, 12, 20),
        status=Lease.Status.ACTIVE,
    )
    Lease.objects.create(
        organization=p["org"],
        property=p["parking"],
        tenant=p["tenant"],
        start_date=dt.date(2026, 12, 6),
        status=Lease.Status.DRAFT,
    )
    Property.objects.create(organization=p["org"], name="Sklep", status=Property.Status.INACTIVE)

    items = overview(p["org"].pk, dt.date(2026, 12, 1), TODAY)["worklist"]
    assert [(i["kind"], i["property_name"], i["date"]) for i in items] == [
        ("due", "Byt 2B", dt.date(2026, 12, 15)),
        ("ending", "Byt 2B", dt.date(2027, 1, 31)),
        ("starting", "Stání G12", dt.date(2026, 12, 20)),
        ("amendment", "Byt 2B", dt.date(2027, 1, 1)),
    ]
    assert items[3]["label"] == "Dodatek č. 1"
    # The parking space is vacant today but already let from the 20th: only "starting" shows.


def test_overview_api(pilot, outsider):
    p = pilot
    url = f"/api/orgs/{p['org'].pk}/overview/"
    response = p["client"].get(url, {"month": "2026-11"})
    assert response.status_code == 200
    assert response.data["month"] == dt.date(2026, 11, 1)
    assert {"expected", "received", "overdue", "worklist", "recent_payments"} <= set(response.data)
    assert p["client"].get(url, {"month": "listopad"}).status_code == 400
    assert outsider["client"].get(url).status_code == 404
    other = outsider["client"].get(f"/api/orgs/{outsider['org'].pk}/overview/").data
    assert other["worklist"] == [] and other["properties"] == 0


def test_documents_to_sign(pilot, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    p = pilot
    Tenant.objects.filter(pk=p["tenant"].pk).update(email="jana@example.test")

    def document(title, kind="contract", name="smlouva.pdf"):
        doc = LeaseDocument(
            organization=p["org"],
            lease=p["lease"],
            kind=kind,
            title=title,
            original_name=name,
            extension=name.rsplit(".", 1)[1],
            content_type="application/pdf",
            size=100,
        )
        doc.file.save(name, ContentFile(synthetic_pdf()), save=True)
        return doc

    mine = document("Smlouva")
    signing.request_signature(mine, p["user"])
    tenants = document("Dodatek č. 1", kind="amendment")
    signing.request_signature(tenants, p["user"], sign_now=True)  # Pre-signed.
    unsigned = document("Dodatek č. 2", kind="amendment")
    document("Předávací protokol", kind="handover")  # Need not be signed.
    scan = document("Starý sken", name="sken.jpg")
    signing.mark_signed(scan, p["user"], None)

    def docs(user):
        data = overview(p["org"].pk, dt.date(2026, 12, 1), TODAY, user)
        return [
            (i["kind"], i["label"])
            for i in data["worklist"]
            if i["kind"] in ("sign_me", "awaiting_tenant", "unsigned")
        ]

    assert docs(p["user"]) == [
        ("sign_me", "Smlouva"),
        ("unsigned", "Dodatek č. 2"),
        ("awaiting_tenant", "Dodatek č. 1"),
    ]
    # Another manager does not sign this one, but sees the tenant is still awaited.
    other = get_user_model().objects.create_user("kolega@pilot.test")
    assert ("sign_me", "Smlouva") not in docs(other)
    assert ("awaiting_tenant", "Smlouva") in docs(other)
    assert overview(p["org"].pk, dt.date(2026, 12, 1), TODAY)["worklist"][0]["kind"] != "sign_me"
    item = next(
        i
        for i in overview(p["org"].pk, dt.date(2026, 12, 1), TODAY, p["user"])["worklist"]
        if i["kind"] == "unsigned"
    )
    assert (item["document"], item["pdf"], item["declined"]) == (unsigned.pk, True, False)
