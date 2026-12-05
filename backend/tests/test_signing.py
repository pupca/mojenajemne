"""Signing a lease document: personal link, e-mail code, lock and audit."""

import datetime as dt
import io
import re

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone
from fpdf import FPDF
from pypdf import PdfReader

from leasing.models import LeaseDocument, Tenant
from signing import services
from signing.models import SignatureRequest, Signer


def synthetic_pdf(text="Synthetic contract") -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=12)
    pdf.cell(text=text)
    return bytes(pdf.output())


PDF = synthetic_pdf()


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.APP_BASE_URL = "http://app.test"


@pytest.fixture
def doc(pilot):
    p = pilot
    Tenant.objects.filter(pk=p["tenant"].pk).update(email="jana@example.test")
    response = p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/",
        {"file": SimpleUploadedFile("smlouva.pdf", PDF), "kind": "contract"},
        format="multipart",
    )
    assert response.status_code == 201
    return response.data


def doc_url(p, doc, suffix=""):
    return f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/{doc['id']}/{suffix}"


def request(p, doc, django_capture_on_commit_callbacks, landlord=True):
    with django_capture_on_commit_callbacks(execute=True):
        response = p["client"].post(
            doc_url(p, doc, "signature/"), {"landlord_signs": landlord}, format="json"
        )
    assert response.status_code == 200, response.data
    return response.data


def token_from_mail() -> str:
    return re.search(r"/podpis/([\w-]+)", mail.outbox[-1].body).group(1)


def code_from_mail() -> str:
    return re.search(r"je (\d{6})", mail.outbox[-1].body).group(1)


def send_code(client, token, capture):
    with capture(execute=True):
        return client.post(f"/api/sign/{token}/code/")


def test_full_flow_tenant_and_landlord(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    p["user"].email = "spravce@pilot.test"
    p["user"].save()
    data = request(p, doc, django_capture_on_commit_callbacks)
    assert data["locked"] is True
    assert data["signature"]["status"] == "pending"
    assert [(s["role"], s["name"]) for s in data["signature"]["signers"]] == [
        ("tenant", "Jana Nováková"),
        ("landlord", "spravce@pilot.test"),
    ]
    assert mail.outbox[-1].to == ["jana@example.test"]
    token = token_from_mail()
    assert token not in SignatureRequest.objects.get().document_sha256
    assert not Signer.objects.filter(token_hash=token).exists()  # Only the hash is stored.

    public = Client()  # The tenant has no account.
    info = public.get(f"/api/sign/{token}/").json()
    assert (info["document_title"], info["signer_name"], info["email"]) == (
        "smlouva",
        "Jana Nováková",
        "j•••@example.test",
    )
    pdf = public.get(f"/api/sign/{token}/file/")
    assert b"".join(pdf.streaming_content) == PDF

    assert (
        public.post(
            f"/api/sign/{token}/sign/",
            {"agree": True, "code": "000000"},
            content_type="application/json",
        ).status_code
        == 400
    )
    assert send_code(public, token, django_capture_on_commit_callbacks).status_code == 200
    code = code_from_mail()
    response = public.post(
        f"/api/sign/{token}/sign/", {"code": code}, content_type="application/json"
    )
    assert response.status_code == 400 and "agree" in response.json()
    response = public.post(
        f"/api/sign/{token}/sign/",
        {"code": code, "agree": True},
        content_type="application/json",
        HTTP_USER_AGENT="Synthetic browser",
        REMOTE_ADDR="203.0.113.7",
    )
    assert response.json() == {"status": "pending"}  # Waiting for the landlord.
    tenant = Signer.objects.get(role="tenant")
    assert (tenant.status, tenant.ip_address, tenant.user_agent, tenant.verified_by) == (
        "signed",
        "203.0.113.7",
        "Synthetic browser",
        "e-mailový kód",
    )
    again = public.post(
        f"/api/sign/{token}/sign/", {"code": code, "agree": True}, content_type="application/json"
    )
    assert again.status_code == 409

    # Locked: cannot be deleted while waiting or after signing.
    assert p["client"].delete(doc_url(p, doc)).status_code == 409
    assert public.get(f"/api/sign/{token}/file/?signed=1").status_code == 404  # Not yet.
    with django_capture_on_commit_callbacks(execute=True):
        data = p["client"].post(doc_url(p, doc, "signature/sign/")).data
    assert data["signature"]["status"] == "completed"
    assert SignatureRequest.objects.get().completed_at is not None
    assert p["client"].delete(doc_url(p, doc)).status_code == 409

    # The signed PDF: original page unchanged plus the audit page.
    url = data["signature"]["signed_file_url"]
    signed = b"".join(p["client"].get(url).streaming_content)
    reader = PdfReader(io.BytesIO(signed))
    assert len(reader.pages) == 2
    assert "Synthetic contract" in reader.pages[0].extract_text()
    audit = reader.pages[1].extract_text()
    for expected in (
        "Záznam o elektronickém podpisu",
        "Jana Nováková",
        "203.0.113.7",
        "e-mailový kód",
        SignatureRequest.objects.get().document_sha256,
    ):
        assert "".join(expected.split()) in "".join(audit.split())
    assert data["signature"]["signed_sha256"] == services.sha256(signed)
    # Everybody gets it by e-mail; the tenant can download it through the link too.
    last = mail.outbox[-1]
    assert sorted(last.to) == ["jana@example.test", "spravce@pilot.test"]
    assert last.attachments[0][1] == signed
    assert b"".join(public.get(f"/api/sign/{token}/file/?signed=1").streaming_content) == signed


def test_wrong_codes_are_limited(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks, landlord=False)
    token = token_from_mail()
    public = Client()
    send_code(public, token, django_capture_on_commit_callbacks)
    code = code_from_mail()
    wrong = "111111" if code != "111111" else "222222"
    for _ in range(services.MAX_CODE_ATTEMPTS):
        response = public.post(
            f"/api/sign/{token}/sign/",
            {"code": wrong, "agree": True},
            content_type="application/json",
        )
        assert response.status_code == 400
    response = public.post(
        f"/api/sign/{token}/sign/", {"code": code, "agree": True}, content_type="application/json"
    )
    assert response.status_code == 429  # Even the right code is refused now.
    # A new code needs the cooldown to pass.
    assert send_code(public, token, django_capture_on_commit_callbacks).status_code == 429
    Signer.objects.update(code_sent_at=timezone.now() - dt.timedelta(minutes=2))
    send_code(public, token, django_capture_on_commit_callbacks)
    response = public.post(
        f"/api/sign/{token}/sign/",
        {"code": code_from_mail(), "agree": True},
        content_type="application/json",
    )
    assert response.json() == {"status": "completed"}


def test_expired_code(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks, landlord=False)
    token = token_from_mail()
    public = Client()
    send_code(public, token, django_capture_on_commit_callbacks)
    code = code_from_mail()
    Signer.objects.update(code_expires_at=timezone.now() - dt.timedelta(seconds=1))
    response = public.post(
        f"/api/sign/{token}/sign/", {"code": code, "agree": True}, content_type="application/json"
    )
    assert response.status_code == 400 and "vypršela" in response.json()["detail"]


def test_changed_file_cannot_be_signed(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks, landlord=False)
    token = token_from_mail()
    public = Client()
    send_code(public, token, django_capture_on_commit_callbacks)
    stored = LeaseDocument.objects.get()
    with open(stored.file.path, "ab") as handle:  # Tampering on disk.
        handle.write(b"% changed\n")
    response = public.post(
        f"/api/sign/{token}/sign/",
        {"code": code_from_mail(), "agree": True},
        content_type="application/json",
    )
    assert response.status_code == 409 and "změnil" in response.json()["detail"]
    assert Signer.objects.get().status == "pending"


def test_decline_cancel_and_resend(pilot, doc, django_capture_on_commit_callbacks):
    p = pilot
    request(p, doc, django_capture_on_commit_callbacks, landlord=False)
    first = token_from_mail()
    with django_capture_on_commit_callbacks(execute=True):
        data = p["client"].post(doc_url(p, doc, "signature/resend/")).data
    second = token_from_mail()
    assert first != second and data["signature"]["status"] == "pending"
    assert Client().get(f"/api/sign/{first}/").status_code == 404  # Old link replaced.

    response = Client().post(
        f"/api/sign/{second}/decline/", {"reason": "Chybí garáž."}, content_type="application/json"
    )
    assert response.status_code == 200
    data = p["client"].get(doc_url(p, doc)).data
    assert data["signature"]["status"] == "declined" and data["locked"] is False
    assert data["signature"]["signers"][0]["decline_reason"] == "Chybí garáž."

    # A new request after a decline; cancelling it invalidates the link.
    request(p, doc, django_capture_on_commit_callbacks, landlord=False)
    third = token_from_mail()
    data = p["client"].post(doc_url(p, doc, "signature/cancel/")).data
    assert data["signature"]["status"] == "declined"  # The cancelled one is hidden.
    assert Client().get(f"/api/sign/{third}/").status_code == 404
    assert p["client"].delete(doc_url(p, doc)).status_code == 204


def test_only_pdf_and_contact_with_email(pilot, django_capture_on_commit_callbacks):
    p = pilot
    jpg = (
        p["client"]
        .post(
            f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/",
            {"file": SimpleUploadedFile("sken.jpg", b"\xff\xd8\xff\xe0" + b"0" * 20)},
            format="multipart",
        )
        .data
    )
    response = p["client"].post(doc_url(p, jpg, "signature/"), {}, format="json")
    assert response.status_code == 400 and "PDF" in response.data["detail"]
    pdf = (
        p["client"]
        .post(
            f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/",
            {"file": SimpleUploadedFile("smlouva.pdf", PDF)},
            format="multipart",
        )
        .data
    )
    response = p["client"].post(doc_url(p, pdf, "signature/"), {}, format="json")
    assert response.status_code == 400 and "e-mail" in response.data["detail"]


def test_other_organization_and_bad_tokens(
    pilot, outsider, doc, django_capture_on_commit_callbacks
):
    p = pilot
    assert (
        outsider["client"].post(doc_url(p, doc, "signature/"), {}, format="json").status_code == 404
    )
    request(p, doc, django_capture_on_commit_callbacks, landlord=False)
    assert outsider["client"].post(doc_url(p, doc, "signature/sign/")).status_code == 404
    assert outsider["client"].get(doc_url(p, doc, "signed-file/")).status_code == 404
    for bad in ("x", "a" * 43):
        assert Client().get(f"/api/sign/{bad}/").status_code == 404
        assert Client().get(f"/api/sign/{bad}/file/").status_code == 404
    # Links expire.
    Signer.objects.update(link_sent_at=timezone.now() - services.LINK_TTL - dt.timedelta(days=1))
    assert Client().get(f"/api/sign/{token_from_mail()}/").status_code == 404


def upload(p, name="podepsana.pdf", content=PDF, **data):
    return p["client"].post(
        f"/api/orgs/{p['org'].pk}/leases/{p['lease'].pk}/documents/",
        {"file": SimpleUploadedFile(name, content), **data},
        format="multipart",
    )


def test_unreadable_pdf_cannot_be_requested(pilot, doc):
    p = pilot
    broken = upload(p, content=b"%PDF-1.7\n% not really a pdf\n%%EOF\n").data
    response = p["client"].post(doc_url(p, broken, "signature/"), {}, format="json")
    assert response.status_code == 400 and "PDF nejde přečíst" in response.data["detail"]


def test_already_signed_upload_and_mark(pilot, django_capture_on_commit_callbacks):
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
    assert (
        p["client"].post(doc_url(p, scan, "signature/external/"), {}, format="json").status_code
        == 409
    )

    # Marked afterwards; the mark can be removed again (a mistake), then deleted.
    pdf = upload(p).data
    data = (
        p["client"]
        .post(
            doc_url(p, pdf, "signature/external/"), {"note": "Podepsáno při předání"}, format="json"
        )
        .data
    )
    assert data["signature"]["note"] == "Podepsáno při předání" and data["locked"] is True
    assert data["signature"]["signed_file_url"] is None
    response = p["client"].post(doc_url(p, pdf, "signature/"), {}, format="json")
    assert response.status_code == 409
    data = p["client"].post(doc_url(p, pdf, "signature/cancel/")).data
    assert data["signature"] is None and data["locked"] is False
    assert data["signature_history"][0]["status"] == "cancelled"
    assert p["client"].delete(doc_url(p, pdf)).status_code == 204

    response = upload(p, signed="1", signed_on="zítra")
    assert (
        response.status_code == 400
        and not LeaseDocument.objects.filter(original_name="podepsana.pdf").exists()
    )
