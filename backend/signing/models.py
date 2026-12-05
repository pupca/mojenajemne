"""Electronic signatures of lease documents.

A manager asks the lease's contact person (and optionally themself) to sign a PDF. The
contact signs through a personal link confirmed by a one-time code sent by e-mail; the
manager signs in the app. The document is locked from the request on and its SHA-256 is
checked again at every signature, so everybody signs exactly the same bytes.

Only hashes of the link token and of the codes are stored.
"""

import hashlib
import secrets
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from leasing.models import LeaseDocument, Tenant
from organizations.models import Organization


def sha256(value: str | bytes) -> str:
    data = value.encode() if isinstance(value, str) else value
    return hashlib.sha256(data).hexdigest()


def new_token() -> tuple[str, str]:
    """(token for the link, its hash for the database)."""
    token = secrets.token_urlsafe(32)
    return token, sha256(token)


def signed_document_path(request: "SignatureRequest", filename: str) -> str:
    document = request.document
    folder = f"documents/{document.organization_id}/{document.lease_id}"
    return f"{folder}/signed-{uuid.uuid4().hex}.pdf"


class SignatureRequest(models.Model):
    """One round of signing. EXTERNAL marks a document signed outside the app (paper, another
    tool): it has no signers and is completed right away."""

    class Method(models.TextChoices):
        IN_APP = "in_app", "V aplikaci"
        EXTERNAL = "external", "Mimo aplikaci"

    class Status(models.TextChoices):
        PENDING = "pending", "Čeká na podpis"
        COMPLETED = "completed", "Podepsáno"
        DECLINED = "declined", "Odmítnuto"
        CANCELLED = "cancelled", "Zrušeno"

    organization = models.ForeignKey(Organization, on_delete=models.PROTECT)
    document = models.ForeignKey(
        LeaseDocument, on_delete=models.PROTECT, related_name="signature_requests"
    )
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.IN_APP)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    document_sha256 = models.CharField("otisk dokumentu (SHA-256)", max_length=64)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    # Signed outside the app: when (if known) and how.
    signed_on = models.DateField("podepsáno dne", null=True, blank=True)
    note = models.CharField("poznámka", max_length=300, blank=True)
    # In the app: the original PDF with an audit page, made when the last signer signs.
    signed_file = models.FileField(upload_to=signed_document_path, blank=True)
    signed_sha256 = models.CharField("otisk podepsaného PDF", max_length=64, blank=True)

    class Meta:
        verbose_name = "žádost o podpis"
        verbose_name_plural = "žádosti o podpis"
        ordering = ["-created_at", "-id"]
        constraints = [
            # One open request per document at a time.
            models.UniqueConstraint(
                fields=["document"],
                condition=Q(status="pending"),
                name="one_pending_signature_request_per_document",
            ),
            # A document is signed at most once (in the app or marked as signed outside).
            models.UniqueConstraint(
                fields=["document"],
                condition=Q(status="completed"),
                name="one_completed_signature_per_document",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.document} · {self.get_status_display()}"


class Signer(models.Model):
    class Role(models.TextChoices):
        TENANT = "tenant", "Nájemník"
        LANDLORD = "landlord", "Pronajímatel"

    class Status(models.TextChoices):
        PENDING = "pending", "Čeká"
        SIGNED = "signed", "Podepsáno"
        DECLINED = "declined", "Odmítnuto"

    request = models.ForeignKey(SignatureRequest, on_delete=models.CASCADE, related_name="signers")
    role = models.CharField(max_length=20, choices=Role.choices)
    tenant = models.ForeignKey(Tenant, on_delete=models.SET_NULL, null=True, blank=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    name = models.CharField(max_length=200)
    email = models.EmailField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    # Personal link (tenant signers only).
    token_hash = models.CharField(max_length=64, blank=True, db_index=True)
    link_sent_at = models.DateTimeField(null=True, blank=True)
    # One-time code confirming the signature.
    code_hash = models.CharField(max_length=64, blank=True)
    code_expires_at = models.DateTimeField(null=True, blank=True)
    code_attempts = models.PositiveSmallIntegerField(default=0)
    codes_sent = models.PositiveSmallIntegerField(default=0)
    code_sent_at = models.DateTimeField(null=True, blank=True)
    # Audit of the decision.
    signed_at = models.DateTimeField(null=True, blank=True)
    declined_at = models.DateTimeField(null=True, blank=True)
    decline_reason = models.TextField(blank=True)
    verified_by = models.CharField("ověření", max_length=50, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = "podepisující"
        verbose_name_plural = "podepisující"
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.name} ({self.get_role_display()})"
