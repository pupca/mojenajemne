"""Tenant portal API under /api/portal/.

A portal user sees only the leases where their tenant record is the lease tenant; every
lookup goes through `_leases(user)`, so another lease is reported as not found.
"""

from allauth.socialaccount.models import SocialAccount
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from core.bank import BankAccountError, spayd
from core.dates import month_start
from leasing.models import ChargeRule, Lease, LeaseDocument
from ledger import services as ledger
from ledger.models import Payment
from notifications import services as notify
from organizations import landlord
from signing import services as signing
from signing.api import client_ip, user_agent
from signing.models import SignatureRequest, Signer

PAGE_SIZE = 10  # Portal lists grow every month: the newest ten, older ones page by page (#69).


def _page(request, items) -> dict:
    """One page of a newest-first list (queryset or list): ?page=1 is the newest."""
    count = len(items) if isinstance(items, list) else items.count()
    pages = max(1, -(-count // PAGE_SIZE))
    try:
        page = min(max(int(request.query_params.get("page", 1)), 1), pages)
    except ValueError:
        page = 1
    start = (page - 1) * PAGE_SIZE
    return {
        "results": list(items[start : start + PAGE_SIZE]),
        "count": count,
        "page": page,
        "pages": pages,
    }


def _leases(user):
    return Lease.objects.filter(
        tenant__user=user, organization__suspended_at__isnull=True
    ).select_related("property", "organization", "tenant")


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


def _deposit(lease: Lease) -> dict | None:
    """The deposit the tenant pays (#42), with a QR payment while it is unpaid."""
    deposit = lease.deposits.first()
    if deposit is None:
        return None
    qr = None
    if deposit.status == "pending" and lease.bank_account:
        try:
            qr = spayd(
                lease.bank_account,
                deposit.amount,
                lease.variable_symbol,
                f"Jistota {lease.property.name}",
            )
        except BankAccountError:
            qr = None
    return {
        "amount": deposit.amount,
        "due_date": deposit.due_date,
        "status": deposit.status,
        "received_on": deposit.received_on,
        "returned_on": deposit.returned_on,
        "returned_amount": deposit.returned_amount,
        "qr_payment": qr,
    }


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
    return Response(
        {
            **_lease_summary(lease),
            "tenant_name": lease.tenant.name,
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
            "qr_payment": qr,
            "qr_for": qr_for if qr else None,
            "qr_amount": qr_amount if qr else None,
            "deposit": _deposit(lease),
            # Váš pronajímatel (#101): the profile and the contacts shown to tenants.
            "landlord": landlord.card(lease.organization),
            "documents_to_sign": _documents(lease, request.user)
            .filter(
                signature_requests__status=SignatureRequest.Status.PENDING,
                signature_requests__signers__tenant__user=request.user,
                signature_requests__signers__status=Signer.Status.PENDING,
            )
            .distinct()
            .count(),
        }
    )


def _statement(lease: Lease) -> list[dict]:
    """Per month, newest first: the charges with their status, and the payments that paid them.

    Like the ledger, payments pay the oldest charges first (#103): a payment shows under each
    month it covered, with the part that went there (`amount`) and its full sum (`total`).
    So December's rent paid in November sits under December, a late payment under its month.
    What exceeds all charges stays with the newest month; without charges, a month of its own.
    """
    rows = [{**row, "payments": []} for row in ledger.monthly_history(lease)]
    by_due = sorted(rows, key=lambda r: (r["due_date"], r["period"]))
    open_ = [[row, row["charged"]] for row in by_due]  # Row and what is still unpaid.
    received = Payment.objects.filter(lease=lease, cancelled_at__isnull=True).order_by(
        "received_on", "id"
    )
    alone: dict = {}

    def show(row, payment, amount):
        row["payments"].insert(
            0,
            {
                "id": payment.id,
                "received_on": payment.received_on,
                "amount": amount,
                "total": payment.amount,
            },
        )

    for payment in received:
        left = payment.amount
        while left and open_:
            row, unpaid = open_[0]
            part = min(left, unpaid)
            if part:
                show(row, payment, part)
            left -= part
            if part == unpaid:
                open_.pop(0)
            else:
                open_[0][1] -= part
        if not left:
            continue
        if by_due:
            row = by_due[-1]
        else:
            month = month_start(payment.received_on)
            row = alone.get(month)
            if row is None:
                row = alone[month] = {
                    "period": month,
                    "due_date": None,
                    "charged": 0,
                    "paid": 0,
                    "remaining": 0,
                    "status": None,
                    "items": [],
                    "payments": [],
                }
                rows.append(row)
        show(row, payment, left)
    return sorted(rows, key=lambda r: r["period"], reverse=True)


@api_view(["GET"])
def history(request, lease_id):
    """Months with their charges and received payments, newest first, a page at a time."""
    lease = _lease(request.user, lease_id)
    return Response(_page(request, _statement(lease)))


@api_view(["GET"])
def payments(request, lease_id):
    lease = _lease(request.user, lease_id)
    received = Payment.objects.filter(lease=lease, cancelled_at__isnull=True).order_by(
        "-received_on", "-id"
    )
    data = _page(request, received)
    data["results"] = [
        {"id": p.id, "received_on": p.received_on, "amount": p.amount} for p in data["results"]
    ]
    return Response(data)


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
    # The tenant signs first, then each co-tenant in the same account (#80).
    following = (
        signing.pending_tenant_signer(request, user) if request.status == "pending" else None
    )
    return {
        "method": request.method,
        "status": request.status,
        "status_label": request.get_status_display(),
        "completed_at": request.completed_at,
        "signed_on": request.signed_on,
        "my_status": "pending" if following else (mine.status if mine else None),
        "next_signer": (
            {"id": following.id, "name": following.name, "role": following.role}
            if following
            else None
        ),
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
    data = _page(request, docs)
    data["results"] = [_document_data(d, request.user) for d in data["results"]]
    # Whatever page is shown, the notice at the top lists every document to sign.
    to_sign = docs.filter(
        signature_requests__status=SignatureRequest.Status.PENDING,
        signature_requests__signers__tenant__user=request.user,
        signature_requests__signers__status=Signer.Status.PENDING,
    )
    data["to_sign"] = [_document_data(d, request.user) for d in to_sign]
    return Response(data)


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
        signing.sign_as_tenant(
            pending,
            request.user,
            client_ip(request),
            user_agent(request),
            request.data.get("signer") or None,
        )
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
        signing.decline(
            pending,
            request.user,
            reason,
            client_ip(request),
            user_agent(request),
            request.data.get("signer") or None,
        )
    except signing.SigningError as exc:
        return Response({"detail": str(exc)}, status=exc.status)
    return Response(_document_data(document, request.user), status=status.HTTP_200_OK)


def _notification_settings(lease: Lease) -> dict:
    """The e-mails the tenant may switch off; kinds the organization does not send are hidden."""
    items = []
    for kind, (org_flag, tenant_flag, label) in notify.TENANT_KINDS.items():
        if getattr(lease.organization, org_flag):
            items.append(
                {"kind": kind, "label": label, "enabled": getattr(lease.tenant, tenant_flag)}
            )
    return {"email": lease.tenant.email, "items": items}


@api_view(["GET"])
def account_settings(request):
    """The Nastavení page (#102): the login, and the e-mails per landlord.

    The switches live on the tenant record of each organization, so leases with the same
    landlord share them; `lease` says where to PATCH (`leases/<id>/notifications/`).
    """
    user = request.user
    groups: dict = {}
    for lease in _leases(user).order_by("organization__name", "property__name"):
        group = groups.get(lease.tenant_id)
        if group is None:
            group = groups[lease.tenant_id] = {
                "lease": lease.id,
                "landlord": lease.organization.landlord_display_name,
                "leases": [],
                **_notification_settings(lease),
            }
        group["leases"].append(lease.property.name)
    return Response(
        {
            "email": user.email,
            "google": SocialAccount.objects.filter(user=user, provider="google").exists(),
            "has_password": user.has_usable_password(),
            "landlords": list(groups.values()),
        }
    )


@api_view(["GET", "PATCH"])
def notification_settings(request, lease_id):
    """GET the tenant's e-mail settings; PATCH {"<kind>": true|false} (#44)."""
    lease = _lease(request.user, lease_id)
    if request.method == "PATCH":
        allowed = {
            kind: tenant_flag
            for kind, (org_flag, tenant_flag, _) in notify.TENANT_KINDS.items()
            if getattr(lease.organization, org_flag)
        }
        changed = []
        for kind, value in request.data.items():
            if kind not in allowed or not isinstance(value, bool):
                return Response(
                    {"detail": "Toto upozornění nejde nastavit."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            setattr(lease.tenant, allowed[kind], value)
            changed.append(allowed[kind])
        if changed:
            lease.tenant.save(update_fields=changed)
    return Response(_notification_settings(lease))
