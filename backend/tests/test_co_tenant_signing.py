"""Co-tenants sign in the tenant's portal account, after the tenant (#80)."""

import datetime as dt
import io

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from pypdf import PdfReader

from leasing.models import LeaseCoTenant, Tenant
from ledger.overview import overview
from signing.models import SignatureRequest, Signer

from .portal_helpers import tenant_client
from .test_signing import doc_url, portal_doc, upload


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.APP_BASE_URL = "http://app.test"


@pytest.fixture
def people(pilot):
    Tenant.objects.filter(pk=pilot["tenant"].pk).update(email="jana@example.test")
    lease = pilot["lease"]
    return [
        LeaseCoTenant.objects.create(lease=lease, position=0, name="Petr Novák"),
        LeaseCoTenant.objects.create(
            lease=lease, position=1, name="Eva Nováková", email="eva@example.test"
        ),
    ]


def ask(p, capture, **data):
    doc = upload(p, kind="contract").data
    with capture(execute=True):
        response = p["client"].post(doc_url(p, doc, "signature/"), data, format="json")
    return doc, response


def signature(client, p, doc):
    return client.get(f"/api/portal/leases/{p['lease'].pk}/documents/").json()["results"][0][
        "signature"
    ]


def test_tenant_then_chosen_co_tenant_sign(pilot, people, django_capture_on_commit_callbacks):
    p = pilot
    petr, eva = people
    refused = ask(p, django_capture_on_commit_callbacks, co_tenants=["nope"])[1]
    assert refused.status_code == 400
    doc, response = ask(p, django_capture_on_commit_callbacks, co_tenants=[str(petr.pk)])
    assert response.status_code == 200, response.data
    assert [(s["role"], s["name"]) for s in response.data["signature"]["signers"]] == [
        ("tenant", "Jana Nováková"),
        ("co_tenant", "Petr Novák"),
        ("landlord", "spravce@pilot.test"),
    ]
    tenant = tenant_client()
    sign = portal_doc(p, doc, "sign/")

    state = signature(tenant, p, doc)
    assert state["next_signer"]["role"] == "tenant" and state["my_status"] == "pending"
    co_signer = Signer.objects.get(role="co_tenant")
    # The co-tenant signs only after the tenant; a strange id is not theirs.
    early = tenant.post(sign, {"agree": True, "signer": str(co_signer.pk)}, "application/json")
    assert early.status_code == 409 and "za sebe" in early.json()["detail"]
    for bad in ("x", "01a24916-f8e9-703c-bacd-63e4041932b7"):
        response = tenant.post(sign, {"agree": True, "signer": bad}, "application/json")
        assert response.status_code == 403

    assert tenant.post(sign, {"agree": True}, "application/json").status_code == 200
    state = signature(tenant, p, doc)
    assert state["my_status"] == "pending"
    assert state["next_signer"] == {
        "id": str(co_signer.pk),
        "name": "Petr Novák",
        "role": "co_tenant",
    }
    listed = tenant.get(f"/api/portal/leases/{p['lease'].pk}/documents/").json()
    assert [d["id"] for d in listed["to_sign"]] == [doc["id"]]
    assert tenant.get(f"/api/portal/leases/{p['lease'].pk}/").json()["documents_to_sign"] == 1
    # A reminder still goes to the tenant while a co-tenant has not signed.
    with django_capture_on_commit_callbacks(execute=True):
        assert p["client"].post(doc_url(p, doc, "signature/remind/")).status_code == 200
    assert mail.outbox[-1].to == ["jana@example.test"]
    # The overview still waits for the tenant's side (seen by a manager who does not sign).
    colleague = get_user_model().objects.create_user("kolega@pilot.test")
    items = overview(p["org"].pk, dt.date(2026, 12, 1), dt.date(2026, 12, 6), colleague)
    assert any(i["kind"] == "awaiting_tenant" for i in items["worklist"])

    response = tenant.post(
        sign,
        {"agree": True, "signer": str(co_signer.pk)},
        "application/json",
        REMOTE_ADDR="203.0.113.9",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["signature"]["next_signer"] is None
    assert response.json()["signature"]["my_status"] == "signed"
    co_signer.refresh_from_db()
    assert co_signer.verified_by == "portál nájemníka, společný účet smlouvy"
    assert (co_signer.email, co_signer.ip_address) == ("", "203.0.113.9")

    with django_capture_on_commit_callbacks(execute=True):
        data = p["client"].post(doc_url(p, doc, "signature/sign/")).data
    assert data["signature"]["status"] == "completed"
    reader = PdfReader(io.BytesIO(b"".join(p["client"].get(data["url"]).streaming_content)))
    signatures = " ".join(reader.pages[1].extract_text().split())
    assert "Jana Nováková" in signatures and "Petr Novák" in signatures
    assert "Eva Nováková" not in signatures
    audit = "".join(reader.pages[2].extract_text().split())
    assert "portálnájemníka,společnýúčetsmlouvy" in audit
    # The signed PDF goes to the tenant and the manager, not to the co-tenants.
    assert sorted(mail.outbox[-1].to) == ["jana@example.test"]


def test_all_co_tenants_by_default_and_a_co_tenant_declines(
    pilot, people, django_capture_on_commit_callbacks
):
    p = pilot
    doc, response = ask(p, django_capture_on_commit_callbacks)
    roles = [s["role"] for s in response.data["signature"]["signers"]]
    assert roles == ["tenant", "co_tenant", "co_tenant", "landlord"]
    tenant = tenant_client()
    assert (
        tenant.post(portal_doc(p, doc, "sign/"), {"agree": True}, "application/json").status_code
        == 200
    )
    petr = Signer.objects.get(name="Petr Novák")
    response = tenant.post(
        portal_doc(p, doc, "decline/"),
        {"reason": "Nesouhlasí s garáží.", "signer": str(petr.pk)},
        "application/json",
    )
    assert response.status_code == 200
    assert SignatureRequest.objects.get().status == "declined"
    petr.refresh_from_db()
    assert (petr.status, petr.decline_reason) == ("declined", "Nesouhlasí s garáží.")


def test_upload_with_no_co_tenant_chosen(pilot, people, django_capture_on_commit_callbacks):
    p = pilot
    with django_capture_on_commit_callbacks(execute=True):
        response = upload(p, request_signature="1", co_tenants="")
    assert response.status_code == 201, response.data
    assert [s["role"] for s in response.data["signature"]["signers"]] == ["tenant", "landlord"]
