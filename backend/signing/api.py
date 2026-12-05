"""Signing API.

Manager actions live on the lease document (leasing.api.LeaseDocumentViewSet). The views
here are public: the personal link token is the only credential, so they use no session
authentication and never reveal more than the one document and signer.
"""

from django.http import FileResponse
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import services
from .models import SignatureRequest, Signer


def client_ip(request) -> str | None:
    return request.META.get("REMOTE_ADDR") or None


def user_agent(request) -> str:
    return request.META.get("HTTP_USER_AGENT", "")


def signature_data(signature: SignatureRequest | None) -> dict | None:
    if signature is None:
        return None
    document = signature.document
    lease_url = f"/api/orgs/{document.organization_id}/leases/{document.lease_id}"
    base = f"{lease_url}/documents/{document.pk}"
    creator = signature.created_by
    return {
        "id": signature.id,
        "method": signature.method,
        "status": signature.status,
        "status_label": signature.get_status_display(),
        "created_at": signature.created_at,
        "created_by": (creator.get_full_name() or creator.email) if creator else "",
        "completed_at": signature.completed_at,
        "signed_on": signature.signed_on,
        "note": signature.note,
        "document_sha256": signature.document_sha256,
        "signed_sha256": signature.signed_sha256,
        "signed_file_url": f"{base}/signed-file/" if signature.signed_file else None,
        "signers": [
            {
                "id": s.id,
                "role": s.role,
                "name": s.name,
                "email": s.email,
                "status": s.status,
                "signed_at": s.signed_at,
                "declined_at": s.declined_at,
                "decline_reason": s.decline_reason,
                "verified_by": s.verified_by,
                "ip_address": s.ip_address,
                "user_agent": s.user_agent,
            }
            for s in signature.signers.all()
        ],
    }


def mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}{'•' * max(len(name) - 1, 2)}@{domain}" if domain else ""


def _signer_or_404(token: str) -> Signer | None:
    return services.signer_by_token(token)


def _error(exc: services.SigningError) -> Response:
    return Response({"detail": str(exc)}, status=exc.status)


NOT_FOUND = Response(
    {"detail": "Odkaz k podpisu neplatí. Požádejte pronajímatele o nový."},
    status=status.HTTP_404_NOT_FOUND,
)


def _public(view):
    view = permission_classes([AllowAny])(view)
    return authentication_classes([])(view)


@api_view(["GET"])
@_public
def detail(request, token):
    signer = _signer_or_404(token)
    if signer is None:
        return Response(NOT_FOUND.data, status=404)
    signature = signer.request
    document = signature.document
    return Response(
        {
            "document_title": document.title,
            "document_kind": document.get_kind_display(),
            "organization": signature.organization.name,
            "property": document.lease.property.name,
            "address": document.lease.property.address,
            "signer_name": signer.name,
            "email": mask_email(signer.email),
            "signer_status": signer.status,
            "status": signature.status,
            "document_sha256": signature.document_sha256,
            "code_sent": bool(signer.code_hash),
            "signed_file": bool(signature.signed_file),
            "signers": [
                {"name": s.name, "role": s.role, "status": s.status, "signed_at": s.signed_at}
                for s in signature.signers.all()
            ],
        }
    )


@api_view(["GET"])
@_public
def document_file(request, token):
    signer = _signer_or_404(token)
    if signer is None:
        return Response(NOT_FOUND.data, status=404)
    signature = signer.request
    document = signature.document
    signed = request.query_params.get("signed") == "1"
    if signed and not signature.signed_file:
        return Response({"detail": "Podepsané PDF zatím není."}, status=404)
    response = FileResponse(
        (signature.signed_file if signed else document.file).open("rb"),
        as_attachment=request.query_params.get("download") == "1",
        filename=f"{document.title} - podepsáno.pdf" if signed else document.original_name,
        content_type="application/pdf",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Frame-Options"] = "SAMEORIGIN"
    return response


@api_view(["POST"])
@_public
def send_code(request, token):
    signer = _signer_or_404(token)
    if signer is None:
        return Response(NOT_FOUND.data, status=404)
    try:
        services.send_code(signer)
    except services.SigningError as exc:
        return _error(exc)
    return Response({"email": mask_email(signer.email)})


@api_view(["POST"])
@_public
def sign(request, token):
    signer = _signer_or_404(token)
    if signer is None:
        return Response(NOT_FOUND.data, status=404)
    if request.data.get("agree") is not True:
        return Response(
            {"agree": "Potvrďte, že jste dokument přečetli a souhlasíte s ním."}, status=400
        )
    try:
        signature = services.sign(
            signer, str(request.data.get("code", "")), client_ip(request), user_agent(request)
        )
    except services.SigningError as exc:
        return _error(exc)
    return Response({"status": signature.status})


@api_view(["POST"])
@_public
def decline(request, token):
    signer = _signer_or_404(token)
    if signer is None:
        return Response(NOT_FOUND.data, status=404)
    reason = str(request.data.get("reason", "")).strip()
    if not reason:
        return Response({"reason": "Napište pronajímateli důvod."}, status=400)
    try:
        services.decline(signer, reason, client_ip(request), user_agent(request))
    except services.SigningError as exc:
        return _error(exc)
    return Response({"status": "declined"})
