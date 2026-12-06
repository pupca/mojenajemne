"""Signing a lease document: the tenant signs in the portal, the manager in the app."""

import io

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfReader

from leasing.models import LeaseDocument, Tenant
from signing import services
from signing.models import SignatureRequest, Signer

from .portal_helpers import synthetic_pdf, tenant_client

PDF = synthetic_pdf()


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.APP_BASE_URL = "http://app.test"


def docs_url(p):
    return f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/"


def doc_url(p, doc, suffix=""):
    return f"{docs_url(p)}{doc['id']}/{suffix}"


def portal_doc(p, doc, suffix=""):
    return f"/api/portal/leases/{p['lease'].pk}/documents/{doc['id']}/{suffix}"


def upload(p, name="smlouva.pdf", content=PDF, **data):
    headers = {k: data.pop(k) for k in list(data) if k.startswith("HTTP_")}
    return p["client"].post(
        docs_url(p),
        {"file": SimpleUploadedFile(name, content), **data},
        format="multipart",
        **headers,
    )


@pytest.fixture
def doc(pilot):
    Tenant.objects.filter(pk=pilot["tenant"].pk).update(email="jana@example.test")
    response = upload(pilot, kind="contract")
    assert response.status_code == 201
    return response.data


def request(p, doc, capture, sign_now=False):
    with capture(execute=True):
        response = p["client"].post(
            doc_url(p, doc, "signature/"), {"sign_now": sign_now}, format="json"
        )
    assert response.status_code == 200, response.data
    return response.data


def test_full_flow_in_portal(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    p["user"].email = "spravce@pilot.test"
    p["user"].save()
    data = request(p, doc, django_capture_on_commit_callbacks)
    assert data["locked"] is True and data["signature"]["status"] == "pending"
    assert [(s["role"], s["name"]) for s in data["signature"]["signers"]] == [
        ("tenant", "Jana Nováková"),
        ("landlord", "spravce@pilot.test"),
    ]
    # The contact had no account: the request invites her to the portal.
    invitation = mail.outbox[-1]
    assert invitation.to == ["jana@example.test"]
    assert "smlouva" in invitation.body and "/heslo/" in invitation.body
    assert ">Nastavit heslo</a>" in invitation.alternatives[0][0]
    tenant = tenant_client()

    listed = tenant.get(f"/api/portal/leases/{p['lease'].pk}/documents/").json()
    assert [(d["title"], d["signature"]["my_status"]) for d in listed["results"]] == [
        ("smlouva", "pending")
    ]
    assert [d["id"] for d in listed["to_sign"]] == [doc["id"]]
    original = tenant.get(portal_doc(p, doc, "file/"))
    assert b"".join(original.streaming_content) == PDF
    # The signing dialog shows the PDF in an iframe on the same site; others may not frame it.
    preview = tenant.get(portal_doc(p, doc, "file/") + "?inline=1")
    assert preview["X-Frame-Options"] == "SAMEORIGIN"
    assert preview["Content-Disposition"].startswith("inline")

    url = portal_doc(p, doc, "sign/")
    assert tenant.post(url, {}, content_type="application/json").status_code == 400
    response = tenant.post(
        url,
        {"agree": True},
        content_type="application/json",
        HTTP_USER_AGENT="Synthetic browser",
        REMOTE_ADDR="203.0.113.7",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["signature"]["my_status"] == "signed"
    signer = Signer.objects.get(role="tenant")
    assert (signer.ip_address, signer.user_agent) == ("203.0.113.7", "Synthetic browser")
    assert signer.verified_by.startswith("přihlášení do portálu nájemníka")
    again = tenant.post(url, {"agree": True}, content_type="application/json")
    assert again.status_code == 409

    assert p["client"].delete(doc_url(p, doc)).status_code == 409
    with django_capture_on_commit_callbacks(execute=True):
        data = p["client"].post(doc_url(p, doc, "signature/sign/")).data
    assert data["signature"]["status"] == "completed" and data["signature"]["signed"] is True

    # Only the signed PDF can be downloaded now: original page, signatures page, audit page.
    signed = b"".join(p["client"].get(data["url"]).streaming_content)
    assert b"".join(tenant.get(portal_doc(p, doc, "file/")).streaming_content) == signed
    reader = PdfReader(io.BytesIO(signed))
    assert len(reader.pages) == 3
    assert "Synthetic contract" in reader.pages[0].extract_text()
    signatures = " ".join(reader.pages[1].extract_text().split())
    for expected in ("Podpisy", "pronajímatel", "nájemce", "Jana Nováková", "ověřeno"):
        assert expected in signatures
    audit = "".join(reader.pages[2].extract_text().split())
    for expected in ("Záznamoelektronickémpodpisu", "203.0.113.7", "přihlášenídoportálu"):
        assert expected in audit
    assert SignatureRequest.objects.get().document_sha256 in audit
    assert data["signature"]["signed_sha256"] == services.sha256(signed)
    last = mail.outbox[-1]
    assert sorted(last.to) == ["jana@example.test", "spravce@pilot.test"]
    assert last.attachments[0][1] == signed
    assert last.attachments[0][0] == "smlouva - podepsáno.pdf"
    assert "<strong>smlouva</strong>" in last.alternatives[0][0]


def test_only_the_contact_signs(pilot, outsider, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks)
    # The manager has no portal access to the lease, the outsider neither.
    for client in (p["client"], outsider["client"]):
        assert client.get(portal_doc(p, doc)).status_code == 404
        response = client.post(portal_doc(p, doc, "sign/"), {"agree": True}, format="json")
        assert response.status_code == 404
    assert outsider["client"].post(doc_url(p, doc, "signature/sign/")).status_code == 404
    assert outsider["client"].get(doc_url(p, doc, "file/")).status_code == 404
    assert Signer.objects.get(role="tenant").status == "pending"


def test_changed_file_cannot_be_signed(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks)
    tenant = tenant_client()
    stored = LeaseDocument.objects.get()
    with open(stored.file.path, "ab") as handle:  # Tampering on disk.
        handle.write(b"% changed\n")
    response = tenant.post(portal_doc(p, doc, "sign/"), {"agree": True}, "application/json")
    assert response.status_code == 409 and "změnil" in response.json()["detail"]
    assert Signer.objects.get(role="tenant").status == "pending"


def test_decline_remind_and_cancel(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks)
    tenant = tenant_client()
    # Once she can log in, a reminder is a plain notice with the portal link.
    with django_capture_on_commit_callbacks(execute=True):
        data = p["client"].post(doc_url(p, doc, "signature/remind/")).data
    assert data["signature"]["status"] == "pending"
    assert "/portal/" in mail.outbox[-1].body and "/heslo/" not in mail.outbox[-1].body

    response = tenant.post(
        portal_doc(p, doc, "decline/"), {"reason": "Chybí garáž."}, "application/json"
    )
    assert response.status_code == 200
    data = p["client"].get(doc_url(p, doc)).data
    assert data["signature"]["status"] == "declined" and data["locked"] is False
    assert data["signature"]["signers"][0]["decline_reason"] == "Chybí garáž."

    # A new request after the decline; cancelling it leaves the document open again.
    request(p, doc, django_capture_on_commit_callbacks)
    data = p["client"].post(doc_url(p, doc, "signature/cancel/")).data
    assert data["signature"]["status"] == "declined"  # The cancelled one is not shown.
    response = tenant.post(portal_doc(p, doc, "sign/"), {"agree": True}, "application/json")
    assert response.status_code == 409
    assert p["client"].delete(doc_url(p, doc)).status_code == 204


def test_only_pdf_and_contact_with_email(pilot):
    p = pilot
    # A contact without e-mail (data from before #58 made it required).
    Tenant.objects.filter(pk=p["tenant"].pk).update(email="")
    jpg = upload(p, name="sken.jpg", content=b"\xff\xd8\xff\xe0" + b"0" * 20).data
    response = p["client"].post(doc_url(p, jpg, "signature/"), {}, format="json")
    assert response.status_code == 400 and "PDF" in response.data["detail"]
    pdf = upload(p).data
    response = p["client"].post(doc_url(p, pdf, "signature/"), {}, format="json")
    assert response.status_code == 400 and "e-mail" in response.data["detail"]


def test_unreadable_pdf_cannot_be_requested(pilot, doc):
    p = pilot
    broken = upload(p, content=b"%PDF-1.7\n% not really a pdf\n%%EOF\n").data
    response = p["client"].post(doc_url(p, broken, "signature/"), {}, format="json")
    assert response.status_code == 400 and "PDF nejde přečíst" in response.data["detail"]


def test_already_signed_upload_and_mark(pilot):
    p = pilot
    # Uploaded as signed (a paper contract scanned earlier), any format.
    response = upload(
        p,
        name="sken.jpg",
        content=b"\xff\xd8\xff\xe0" + b"0" * 20,
        signed="1",
        signed_on="2026-08-28",
    )
    assert response.status_code == 201, response.data
    scan = response.data
    assert scan["locked"] is True
    assert (scan["signature"]["method"], scan["signature"]["status"]) == ("external", "completed")
    assert str(scan["signature"]["signed_on"]) == "2026-08-28"
    assert p["client"].delete(doc_url(p, scan)).status_code == 409
    response = p["client"].post(doc_url(p, scan, "signature/external/"), {}, format="json")
    assert response.status_code == 409

    # Marked afterwards; the mark can be removed again (a mistake), then deleted.
    pdf = upload(p).data
    data = (
        p["client"]
        .post(doc_url(p, pdf, "signature/external/"), {"note": "Při předání"}, format="json")
        .data
    )
    assert data["signature"]["note"] == "Při předání" and data["locked"] is True
    assert data["signature"]["signed"] is False
    response = p["client"].post(doc_url(p, pdf, "signature/"), {}, format="json")
    assert response.status_code == 409
    data = p["client"].post(doc_url(p, pdf, "signature/cancel/")).data
    assert data["signature"] is None and data["locked"] is False
    assert data["signature_history"][0]["status"] == "cancelled"
    assert p["client"].delete(doc_url(p, pdf)).status_code == 204

    response = upload(p, signed="1", signed_on="zítra")
    assert response.status_code == 400
    assert not LeaseDocument.objects.filter(original_name="smlouva.pdf").exists()


def test_upload_and_request_signature_at_once(pilot, django_capture_on_commit_callbacks):
    p = pilot
    # Without the contact's e-mail the request fails and nothing is stored.
    Tenant.objects.filter(pk=p["tenant"].pk).update(email="")  # From before #58.
    response = upload(p, request_signature="1", sign_now="1")
    assert response.status_code == 400 and "e-mail" in response.data["signature"]
    assert not LeaseDocument.objects.filter(lease=p["lease"]).exists()
    response = upload(
        p, name="sken.jpg", content=b"\xff\xd8\xff\xe0" + b"0" * 20, request_signature="1"
    )
    assert response.status_code == 400 and "PDF" in response.data["signature"]
    assert not LeaseDocument.objects.filter(lease=p["lease"]).exists()

    Tenant.objects.filter(pk=p["tenant"].pk).update(email="jana@example.test")
    with django_capture_on_commit_callbacks(execute=True):
        response = upload(
            p, request_signature="1", sign_now="1", HTTP_USER_AGENT="Synthetic browser"
        )
    assert response.status_code == 201, response.data
    data = response.data
    assert data["locked"] is True
    assert data["signature"]["status"] == "pending"
    # The manager signed right away; only the tenant remains.
    assert [(s["role"], s["status"]) for s in data["signature"]["signers"]] == [
        ("tenant", "pending"),
        ("landlord", "signed"),
    ]
    landlord = data["signature"]["signers"][1]
    assert landlord["name"] == "spravce@pilot.test"  # No name in the account: the e-mail.
    assert landlord["verified_by"].startswith("přihlášení do aplikace")
    assert landlord["user_agent"] == "Synthetic browser"
    assert any("jana@example.test" in m.to for m in mail.outbox)


def test_landlord_signs_with_the_current_name(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks)
    p["user"].first_name, p["user"].last_name = "Petra", "Správcová"
    p["user"].save()
    data = p["client"].post(doc_url(p, doc, "signature/sign/")).data
    landlord = next(s for s in data["signature"]["signers"] if s["role"] == "landlord")
    assert (landlord["name"], landlord["status"]) == ("Petra Správcová", "signed")


def test_signature_font_has_all_czech_letters():
    from fontTools.ttLib import TTFont

    from signing.pdf import FONTS

    letters = "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ"
    cmap = TTFont(FONTS / "MsMadi-Regular.ttf").getBestCmap()
    assert [c for c in letters if ord(c) not in cmap] == []


def test_hidden_signed_document_is_not_in_the_portal(
    pilot, doc, django_capture_on_commit_callbacks
):
    """#72: hiding a signed document hides it from the tenant; while she signs it cannot."""
    p = pilot
    p["client"].patch(doc_url(p, doc), {"published": False}, format="json")
    data = request(p, doc, django_capture_on_commit_callbacks, sign_now=True)
    assert data["published"] is True  # Asking for a signature publishes it.

    refused = p["client"].patch(doc_url(p, doc), {"published": False}, format="json")
    assert refused.status_code == 400 and "čeká na podpis" in str(refused.data["published"])

    tenant = tenant_client()
    listing = f"/api/portal/leases/{p['lease'].pk}/documents/"
    assert [d["id"] for d in tenant.get(listing).json()["results"]] == [doc["id"]]
    response = tenant.post(portal_doc(p, doc, "sign/"), {"agree": True}, "application/json")
    assert response.status_code == 200
    signed = tenant.get(listing).json()
    assert signed["results"][0]["id"] == doc["id"] and signed["to_sign"] == []  # She keeps it.

    hidden = p["client"].patch(doc_url(p, doc), {"published": False}, format="json")
    assert hidden.status_code == 200 and hidden.data["published"] is False
    assert tenant.get(listing).json()["results"] == []
    assert tenant.get(portal_doc(p, doc, "file/")).status_code == 404
