"""Tenant portal: invitation, password, and what a tenant may see."""

import datetime as dt

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from leasing.models import Lease, Property, Tenant
from ledger.models import Payment

from .portal_helpers import password_link_from_mail, synthetic_pdf, tenant_client


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.APP_BASE_URL = "http://app.test"


def invite(p, capture, tenant=None):
    tenant = tenant or p["tenant"]
    with capture(execute=True):
        return p["client"].post(f"/api/orgs/{p['org'].pk}/tenants/{tenant.pk}/portal-invite/")


@pytest.fixture
def jana(pilot):
    Tenant.objects.filter(pk=pilot["tenant"].pk).update(email="Jana@Example.test")
    pilot["tenant"].refresh_from_db()
    return pilot["tenant"]


def test_invitation_and_password(pilot, jana, django_capture_on_commit_callbacks):
    p = pilot
    response = invite(p, django_capture_on_commit_callbacks)
    assert response.status_code == 200, response.data
    assert response.data["portal_status"] == "invited"
    assert mail.outbox[-1].to == ["jana@example.test"]
    uid, token = password_link_from_mail()

    public = Client()
    check = public.post(
        "/api/auth/password/check/", {"uid": uid, "token": token}, "application/json"
    )
    assert check.json() == {"email": "jana@example.test"}
    weak = public.post(
        "/api/auth/password/set/",
        {"uid": uid, "token": token, "password": "123"},
        "application/json",
    )
    assert weak.status_code == 400 and weak.json()["password"]
    client = tenant_client()
    me = client.get("/api/auth/me/").json()
    assert (me["portal"], me["organizations"]) == (True, [])
    # The link works once.
    again = public.post(
        "/api/auth/password/set/",
        {"uid": uid, "token": token, "password": "Jine-heslo-2026"},
        "application/json",
    )
    assert again.status_code == 400
    lease = p["client"].get(f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/").data
    assert lease["tenant_detail"]["portal_status"] == "active"
    # The portal login works with the e-mail and the new password.
    assert Client().login(username="jana@example.test", password="Pevne-heslo-2026")


def test_invite_rules(pilot, outsider, jana, django_capture_on_commit_callbacks):
    p = pilot
    lonely = Tenant.objects.create(
        organization=p["org"], name="Bez smlouvy", email="b@example.test"
    )
    assert invite(p, django_capture_on_commit_callbacks, lonely).status_code == 400
    Tenant.objects.filter(pk=jana.pk).update(email="")
    response = invite(p, django_capture_on_commit_callbacks)
    assert response.status_code == 400 and "e-mail" in response.data["detail"]
    url = f"/api/orgs/{p['org'].pk}/tenants/{jana.pk}/portal-invite/"
    assert outsider["client"].post(url).status_code == 404


def test_existing_account_is_reused(pilot, jana, django_capture_on_commit_callbacks):
    p = pilot
    existing = get_user_model().objects.create_user(
        "jana@example.test", email="jana@example.test", password="Jeji-heslo-2026"
    )
    invite(p, django_capture_on_commit_callbacks)
    jana.refresh_from_db()
    assert jana.user == existing and get_user_model().objects.count() == 2
    assert "/heslo/" not in mail.outbox[-1].body  # She already has a password.


def test_portal_shows_only_own_lease(pilot, outsider, jana, django_capture_on_commit_callbacks):
    p = pilot
    invite(p, django_capture_on_commit_callbacks)
    client = tenant_client()
    Payment.objects.create(
        organization=p["org"], lease=p["lease"], received_on=dt.date(2026, 6, 3), amount=28_000_00
    )
    assert [lease["id"] for lease in client.get("/api/portal/leases/").json()] == [
        str(p["lease"].pk)
    ]
    detail = client.get(f"/api/portal/leases/{p['lease'].pk}/").json()
    assert detail["variable_symbol"] == "2026002"
    assert [m["amount"] for m in detail["monthly"]] == [25_000_00, 3_000_00]
    received = client.get(f"/api/portal/leases/{p['lease'].pk}/payments/").json()
    assert received["results"][0]["amount"] == 28_000_00

    # Another lease, also of another organization, does not exist for her.
    other = Lease.objects.create(
        organization=outsider["org"],
        property=Property.objects.create(organization=outsider["org"], name="Byt 1A"),
        tenant=Tenant.objects.create(organization=outsider["org"], name="Ota Cizí"),
        start_date=dt.date(2026, 1, 1),
    )
    assert client.get(f"/api/portal/leases/{other.pk}/").status_code == 404
    # Nor for someone who is not the lease's tenant any more.
    p["lease"].tenant = Tenant.objects.create(organization=p["org"], name="Petr Nový")
    p["lease"].save()
    assert client.get(f"/api/portal/leases/{p['lease'].pk}/").status_code == 404


def test_portal_documents_are_the_published_ones(pilot, jana, django_capture_on_commit_callbacks):
    p = pilot
    invite(p, django_capture_on_commit_callbacks)
    client = tenant_client()
    url = f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/"
    hidden = (
        p["client"]
        .post(
            url,
            {"file": SimpleUploadedFile("interni.pdf", synthetic_pdf()), "published": "0"},
            format="multipart",
        )
        .data
    )
    shown = (
        p["client"]
        .post(
            url, {"file": SimpleUploadedFile("protokol.pdf", synthetic_pdf())}, format="multipart"
        )
        .data
    )
    assert (hidden["published"], shown["published"]) == (False, True)
    portal = f"/api/portal/leases/{p['lease'].pk}/documents/"
    assert [d["id"] for d in client.get(portal).json()["results"]] == [shown["id"]]
    assert client.get(f"{portal}{hidden['id']}/file/").status_code == 404
    assert client.get(f"{portal}{shown['id']}/file/").status_code == 200


def test_password_reset(pilot, jana, django_capture_on_commit_callbacks):
    public = Client()
    response = public.post(
        "/api/auth/password/reset/", {"email": "nikdo@example.test"}, "application/json"
    )
    assert response.status_code == 200 and not mail.outbox
    get_user_model().objects.create_user("jana@example.test", email="jana@example.test")
    public.post("/api/auth/password/reset/", {"email": "JANA@example.test"}, "application/json")
    assert mail.outbox[-1].to == ["jana@example.test"] and "/heslo/" in mail.outbox[-1].body


def test_portal_qr_for_the_debt_else_the_monthly_payment(
    pilot, jana, django_capture_on_commit_callbacks
):
    """#66: with nothing owed the QR pays the monthly payment, otherwise what is owed."""
    p = pilot
    invite(p, django_capture_on_commit_callbacks)
    client = tenant_client()
    url = f"/api/portal/leases/{p['lease'].pk}/"

    detail = client.get(url).json()
    assert detail["outstanding"] == 0
    assert (detail["qr_for"], detail["qr_amount"]) == ("monthly", 28_000_00)
    assert "*AM:28000.00*" in detail["qr_payment"] and "*X-VS:2026002" in detail["qr_payment"]

    today = dt.date.today()
    period = f"{today:%Y-%m}"
    generated = p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/charges/generate/", {"period": period}
    )
    assert generated.status_code in (200, 201), generated.data
    Payment.objects.create(
        organization=p["org"], lease=p["lease"], received_on=today, amount=20_000_00
    )
    detail = client.get(url).json()
    assert (detail["qr_for"], detail["qr_amount"]) == ("outstanding", detail["outstanding"])
    assert detail["outstanding"] > 0

    # No account: no QR at all.
    Lease.objects.filter(pk=p["lease"].pk).update(bank_account="")
    detail = client.get(url).json()
    assert (detail["qr_payment"], detail["qr_for"], detail["qr_amount"]) == (None, None, None)


def test_portal_lists_page_by_ten(pilot, jana, django_capture_on_commit_callbacks):
    """#69: payments, months and documents come ten at a time, the newest first."""
    p = pilot
    invite(p, django_capture_on_commit_callbacks)
    client = tenant_client()
    base = f"/api/portal/leases/{p['lease'].pk}/"
    for day in range(1, 13):
        Payment.objects.create(
            organization=p["org"],
            lease=p["lease"],
            received_on=dt.date(2026, 6, day),
            amount=day * 100,
        )
    first = client.get(f"{base}payments/").json()
    assert (first["count"], first["page"], first["pages"]) == (12, 1, 2)
    assert [r["amount"] for r in first["results"]] == [d * 100 for d in range(12, 2, -1)]
    second = client.get(f"{base}payments/?page=2").json()
    assert [r["amount"] for r in second["results"]] == [200, 100]
    # Past the end or nonsense: the nearest existing page.
    assert client.get(f"{base}payments/?page=9").json()["page"] == 2
    assert client.get(f"{base}payments/?page=x").json()["page"] == 1

    url = f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/"
    for n in range(11):
        p["client"].post(
            url, {"file": SimpleUploadedFile(f"d{n}.pdf", synthetic_pdf())}, format="multipart"
        )
    docs = client.get(f"{base}documents/").json()
    assert (docs["count"], len(docs["results"]), docs["to_sign"]) == (11, 10, [])
    assert docs["results"][0]["title"] == "d10"
    assert [d["title"] for d in client.get(f"{base}documents/?page=2").json()["results"]] == ["d0"]

    months = client.get(f"{base}history/").json()
    assert months["page"] == 1 and len(months["results"]) == min(months["count"], 10)
