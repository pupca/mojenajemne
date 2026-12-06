"""Tenant portal API under /api/portal/.

A portal user sees only the leases where their tenant record is the contact person; every
lookup goes through `_leases(user)`, so another lease is reported as not found.
"""

from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.bank import BankAccountError, spayd
from leasing.models import ChargeRule, Lease, LeaseDocument
from ledger import services as ledger
from ledger.models import Payment
from signing import services as signing
from signing.api import client_ip, user_agent
from signing.models import SignatureRequest, Signer


def _leases(user):
    return Lease.objects.filter(contact__user=user).select_related(
        "property", "organization", "contact"
    )


def _lease(user, lease_id) -> Lease:
    return get_object_or_404(_leases(user), pk=lease_id)


def _lease_summary(lease: Lease) -> dict:
    return {
        "id": lease.id,
        "property_name": lease.property.name,
        "address": lease.property.address,
        "organization": lease.organization.name,
        "start_date": lease.start_date,
        "end_date": lease.end_date,
        "status": lease.status,
        "status_label": lease.get_status_display(),
    }


@api_view(["GET"])
def leases(request):
    return Response([_lease_summary(lease) for lease in _leases(request.user)])


@api_view(["GET"])
def lease_detail(request, lease_id):
    lease = _lease(request.user, lease_id)
    balance = ledger.lease_balance(lease)
    today = timezone.localdate()
    rules = ChargeRule.objects.filter(lease=lease, valid_from__lte=today).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=today)
    )
    # QR Platba: the amount owed; with nothing owed, the monthly payment (decided 6. 12. 2026, #66).
    monthly_total = sum(r.amount for r in rules)
    qr = None
    if balance["outstanding"]:
        qr_for, qr_amount = "outstanding", balance["outstanding"]
    else:
        qr_for, qr_amount = "monthly", monthly_total
    if lease.bank_account and qr_amount > 0:
        try:
            qr = spayd(
                lease.bank_account,
                qr_amount,
                lease.variable_symbol,
                f"Najem {lease.property.name}",
            )
        except BankAccountError:
            qr = None
    payments = Payment.objects.filter(lease=lease, cancelled_at__isnull=True).order_by(
        "-received_on", "-id"
    )
    return Response(
        {
            **_lease_summary(lease),
            "tenant_name": lease.contact.name,
            "due_day": lease.due_day,
            "bank_account": lease.bank_account,
            "variable_symbol": lease.variable_symbol,
            "monthly": [
                {"label": r.label, "kind": r.kind, "amount": r.amount}
                for r in rules.order_by("valid_from", "id")
            ],
            "outstanding": balance["outstanding"],
            "overdue": balance["overdue"],
            "credit": balance["credit"],
            "next_due": balance["next_due"],
            "history": balance["history"],
            "qr_payment": qr,
            "qr_for": qr_for if qr else None,
            "qr_amount": qr_amount if qr else None,
            "payments": [
                {"id": p.id, "received_on": p.received_on, "amount": p.amount} for p in payments
            ],
            "documents_to_sign": _documents(lease, request.user)
            .filter(
                signature_requests__status=SignatureRequest.Status.PENDING,
                signature_requests__signers__role=Signer.Role.TENANT,
                signature_requests__signers__status=Signer.Status.PENDING,
            )
            .count(),
        }
    )


def _documents(lease: Lease, user):
    """What the manager published, plus a document waiting for this tenant's signature (#72).

    Requesting a signature publishes the document; the second condition only keeps an open
    request readable. A signed or declined document the manager hid stays hidden.
    """
    waiting = Q(
        signature_requests__signers__tenant__user=user,
        signature_requests__status=SignatureRequest.Status.PENDING,
    )
    return LeaseDocument.objects.filter(lease=lease).filter(Q(published=True) | waiting).distinct()


def _signature(document: LeaseDocument, user) -> dict | None:
    request = signing.active_request(document)
    if request is None:
        return None
    signers = list(request.signers.all())
    mine = next(
        (
            s
            for s in signers
            if s.role == Signer.Role.TENANT and s.tenant and s.tenant.user_id == user.pk
        ),
        None,
    )
    return {
        "method": request.method,
        "status": request.status,
        "status_label": request.get_status_display(),
        "completed_at": request.completed_at,
        "signed_on": request.signed_on,
        "my_status": mine.status if mine else None,
        "signers": [
            {"name": s.name, "role": s.role, "status": s.status, "signed_at": s.signed_at}
            for s in signers
        ],
    }


def _document_data(document: LeaseDocument, user) -> dict:
    base = f"/api/portal/leases/{document.lease_id}/documents/{document.pk}"
    return {
        "id": document.id,
        "title": document.title,
        "kind_label": document.get_kind_display(),
        "created_at": document.created_at,
        "size": document.size,
        "content_type": document.content_type,
        "url": f"{base}/file/",
        "signature": _signature(document, user),
    }


@api_view(["GET"])
def documents(request, lease_id):
    lease = _lease(request.user, lease_id)
    docs = _documents(lease, request.user).order_by("-created_at", "-id")
    return Response([_document_data(d, request.user) for d in docs])


def _document(request, lease_id, document_id) -> LeaseDocument:
    lease = _lease(request.user, lease_id)
    return get_object_or_404(_documents(lease, request.user), pk=document_id)


@xframe_options_sameorigin  # The signing dialog previews the PDF in an iframe.
@api_view(["GET"])
def document_file(request, lease_id, document_id):
    """Once signed in the app, only the signed PDF is available."""
    document = _document(request, lease_id, document_id)
    signed = signing.signed_copy(document)
    inline = (
        request.query_params.get("inline") == "1" and document.content_type == "application/pdf"
    )
    response = FileResponse(
        (signed.signed_file if signed else document.file).open("rb"),
        as_attachment=not inline,
        filename=f"{document.title} - podepsáno.pdf" if signed else document.original_name,
        content_type="application/pdf" if signed else document.content_type,
    )
    response["Cache-Control"] = "private, no-store"
    if not inline:
        response["Content-Security-Policy"] = "sandbox"
    return response


def _pending_request(document: LeaseDocument) -> SignatureRequest | None:
    return document.signature_requests.filter(status=SignatureRequest.Status.PENDING).first()


@api_view(["POST"])
def sign(request, lease_id, document_id):
    document = _document(request, lease_id, document_id)
    if request.data.get("agree") is not True:
        return Response(
            {"agree": "Potvrďte, že jste dokument přečetli a souhlasíte s ním."}, status=400
        )
    pending = _pending_request(document)
    if pending is None:
        return Response({"detail": "Dokument nečeká na váš podpis."}, status=409)
    try:
        signing.sign_as_tenant(pending, request.user, client_ip(request), user_agent(request))
    except signing.SigningError as exc:
        return Response({"detail": str(exc)}, status=exc.status)
    document.refresh_from_db()
    return Response(_document_data(document, request.user))


@api_view(["POST"])
def decline(request, lease_id, document_id):
    document = _document(request, lease_id, document_id)
    reason = str(request.data.get("reason", "")).strip()
    if not reason:
        return Response({"reason": "Napište pronajímateli důvod."}, status=400)
    pending = _pending_request(document)
    if pending is None:
        return Response({"detail": "Dokument nečeká na váš podpis."}, status=409)
    try:
        signing.decline(pending, request.user, reason, client_ip(request), user_agent(request))
    except signing.SigningError as exc:
        return Response({"detail": str(exc)}, status=exc.status)
    return Response(_document_data(document, request.user), status=status.HTTP_200_OK)
