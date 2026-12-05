"""Helpers shared by the manager API (leasing.api) and the tenant portal (portal.api)."""

from django.conf import settings

from .models import SignatureRequest


def client_ip(request) -> str | None:
    """The visitor's address: behind the proxy the last X-Forwarded-For entry, which the proxy
    itself wrote (earlier entries come from the client and can be forged)."""
    if settings.BEHIND_PROXY:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()
        if forwarded:
            return forwarded
    return request.META.get("REMOTE_ADDR") or None


def user_agent(request) -> str:
    return request.META.get("HTTP_USER_AGENT", "")


def signature_data(signature: SignatureRequest | None) -> dict | None:
    """The full record for managers (audit details included)."""
    if signature is None:
        return None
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
        "signed": bool(signature.signed_file),
        "signers": [
            {
                "id": s.id,
                "role": s.role,
                "name": s.name,
                "email": s.email,
                "status": s.status,
                "notified_at": s.notified_at,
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
