"""Signature workflow. Every state change runs in a transaction with the request row locked.

The tenant signs in the portal and the manager in the app; being logged in is the
confirmation. The tenant gets portal access automatically with the first request. Chosen
co-tenants sign after the tenant in the same portal account (#80).
"""

import hashlib
import uuid

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

import mailing
from leasing.models import LeaseDocument
from mailing import Action, Email, b
from notifications import services as notify
from organizations.landlord import address_tenant
from portal import invites

from . import pdf
from .models import SignatureRequest, Signer, sha256


class SigningError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def file_sha256(document: LeaseDocument) -> str:
    with document.file.open("rb") as handle:
        digest = hashlib.sha256()
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _notify_tenant(signer: Signer) -> None:
    """E-mail the contact: a portal invitation if they cannot log in yet, else a notice."""
    document = signer.request.document
    tenant = signer.tenant
    if not invites.can_log_in(tenant):
        invites.invite(tenant, document=document)
        return
    organization = signer.request.organization.name
    mailing.send(
        address_tenant(
            Email(
                subject=f"Dokument k podpisu: {document.title}",
                preheader=f"{organization} vás žádá o podpis dokumentu {document.title}.",
                paragraphs=[
                    f"{b(organization)} vás žádá o podpis dokumentu {b(document.title)} "
                    f"k nájmu {b(document.lease.property.name)}.",
                    "Dokument si v portálu nájemníka přečtěte a podepište, nebo podpis odmítněte "
                    "s uvedením důvodu.",
                ],
                action=Action("Otevřít dokument v portálu", invites.portal_link(document.lease)),
                organization=organization,
            ),
            signer.request.organization,
        ),
        [signer.email],
        organization=signer.request.organization,
        kind="signature_request",
        lease=document.lease,
    )


def active_request(document: LeaseDocument) -> SignatureRequest | None:
    """The request shown on the document: the open or completed one, if any."""
    return (
        document.signature_requests.exclude(status=SignatureRequest.Status.CANCELLED)
        .prefetch_related("signers")
        .first()
    )


def is_locked(document: LeaseDocument) -> bool:
    return document.signature_requests.filter(
        status__in=[SignatureRequest.Status.PENDING, SignatureRequest.Status.COMPLETED]
    ).exists()


def signed_copy(document: LeaseDocument) -> SignatureRequest | None:
    """The completed in-app request whose signed PDF replaces the original for downloads."""
    return (
        document.signature_requests.filter(
            status=SignatureRequest.Status.COMPLETED, method=SignatureRequest.Method.IN_APP
        )
        .exclude(signed_file="")
        .first()
    )


@transaction.atomic
def request_signature(
    document: LeaseDocument,
    user,
    sign_now: bool = False,
    ip=None,
    user_agent: str = "",
    co_tenants: list | None = None,
) -> SignatureRequest:
    """Both parties always sign: the lease tenant in the portal, the manager in the app.

    co_tenants are the ids of the lease's co-tenants who sign too (None = all of them); they
    sign in the tenant's portal account. With sign_now the manager signs right away.
    """
    document = LeaseDocument.objects.select_for_update().get(pk=document.pk)
    if document.extension != "pdf":
        raise SigningError("Podepsat lze jen PDF. Nahrajte dokument jako PDF.", 400)
    if is_locked(document):
        raise SigningError("Dokument už čeká na podpis nebo je podepsaný.")
    try:
        with document.file.open("rb") as handle:
            pdf.check_readable(handle)
    except pdf.UnreadablePdf as exc:
        raise SigningError(f"{exc} K podpisu nahrajte běžné PDF bez hesla.", 400) from exc
    contact = document.lease.tenant
    people = list(document.lease.co_tenants.all())
    if co_tenants is not None:
        wanted = {str(pk) for pk in co_tenants if pk}  # "" in a form = nobody
        if wanted - {str(c.pk) for c in people}:
            raise SigningError("Vybraný další nájemník ke smlouvě nepatří.", 400)
        people = [c for c in people if str(c.pk) in wanted]
    if not contact.email:
        raise SigningError("Nájemník smlouvy nemá e-mail. Doplňte ho v jeho detailu.", 400)
    if not document.published:  # The tenant reads and later keeps what they signed (#72).
        document.published = True
        document.save(update_fields=["published"])
    request = SignatureRequest.objects.create(
        organization=document.organization,
        document=document,
        document_sha256=file_sha256(document),
        created_by=user,
    )
    tenant_signer = Signer.objects.create(
        request=request,
        role=Signer.Role.TENANT,
        tenant=contact,
        name=contact.name,
        email=contact.email,
        notified_at=timezone.now(),
    )
    for person in people:  # No e-mail of their own: everything goes to the tenant.
        Signer.objects.create(
            request=request,
            role=Signer.Role.CO_TENANT,
            tenant=contact,
            co_tenant=person,
            name=person.name,
        )
    landlord = Signer.objects.create(
        request=request,
        role=Signer.Role.LANDLORD,
        user=user,
        name=user.get_full_name() or user.email or user.get_username(),
        email=user.email,
    )
    if sign_now:
        _mark(request, landlord, user, _app_login(user), ip, user_agent)
    transaction.on_commit(lambda: _notify_tenant(tenant_signer))
    return request


@transaction.atomic
def remind(request: SignatureRequest) -> None:
    """Sends the tenant the notice (or the portal invitation) again."""
    request = SignatureRequest.objects.select_for_update().get(pk=request.pk)
    if request.status != SignatureRequest.Status.PENDING:
        raise SigningError("Žádost už není otevřená.")
    if not request.signers.filter(
        role__in=[Signer.Role.TENANT, Signer.Role.CO_TENANT], status=Signer.Status.PENDING
    ).exists():
        raise SigningError("Nájemníci už podepsali.")
    signer = request.signers.get(role=Signer.Role.TENANT)
    signer.notified_at = timezone.now()
    signer.save(update_fields=["notified_at"])
    transaction.on_commit(lambda: _notify_tenant(signer))


@transaction.atomic
def mark_signed(document: LeaseDocument, user, signed_on=None, note: str = "") -> SignatureRequest:
    """The uploaded file is already signed (on paper or elsewhere): record it and lock it."""
    document = LeaseDocument.objects.select_for_update().get(pk=document.pk)
    if is_locked(document):
        raise SigningError("Dokument už čeká na podpis nebo je podepsaný.")
    return SignatureRequest.objects.create(
        organization=document.organization,
        document=document,
        method=SignatureRequest.Method.EXTERNAL,
        status=SignatureRequest.Status.COMPLETED,
        document_sha256=file_sha256(document),
        created_by=user,
        completed_at=timezone.now(),
        signed_on=signed_on,
        note=note.strip()[:300],
    )


@transaction.atomic
def cancel(request: SignatureRequest) -> None:
    """Cancels a pending request, or removes the mark of a document signed outside the app."""
    request = SignatureRequest.objects.select_for_update().get(pk=request.pk)
    external = (
        request.method == SignatureRequest.Method.EXTERNAL
        and request.status == SignatureRequest.Status.COMPLETED
    )
    if request.status != SignatureRequest.Status.PENDING and not external:
        raise SigningError("Zrušit lze jen žádost, která čeká na podpis.")
    request.status = SignatureRequest.Status.CANCELLED
    request.cancelled_at = timezone.now()
    request.save(update_fields=["status", "cancelled_at"])


def _check_open(request: SignatureRequest, signer: Signer) -> None:
    if request.status == SignatureRequest.Status.CANCELLED:
        raise SigningError("Žádost o podpis byla zrušena.", 410)
    if signer.status == Signer.Status.SIGNED:
        raise SigningError("Dokument už jste podepsali.")
    if request.status != SignatureRequest.Status.PENDING or signer.status != Signer.Status.PENDING:
        raise SigningError("Žádost o podpis už není otevřená.")


def _verify_document(request: SignatureRequest) -> None:
    if file_sha256(request.document) != request.document_sha256:
        raise SigningError("Dokument se od vyžádání podpisu změnil. Podpis nelze dokončit.")


def _complete_if_done(request: SignatureRequest) -> None:
    if request.signers.exclude(status=Signer.Status.SIGNED).exists():
        return
    request.status = SignatureRequest.Status.COMPLETED
    request.completed_at = timezone.now()
    content = pdf.signed_pdf(request)
    request.signed_file.save(f"{request.document.title}.pdf", ContentFile(content), save=False)
    request.signed_sha256 = sha256(content)
    request.save(update_fields=["status", "completed_at", "signed_file", "signed_sha256"])
    recipients = sorted({s.email for s in request.signers.all() if s.email})
    title = request.document.title
    organization = request.organization
    lease = request.document.lease
    transaction.on_commit(lambda: _send_signed(title, content, recipients, organization, lease))


def _send_signed(title: str, content: bytes, recipients: list[str], organization, lease) -> None:
    if not recipients:
        return
    mailing.send(
        address_tenant(
            Email(
                subject=f"Podepsáno: {title}",
                preheader=f"Dokument {title} podepsaly všechny strany.",
                paragraphs=[
                    f"dokument {b(title)} podepsaly všechny strany.",
                    "Podepsané PDF je v příloze. Za původními stránkami najdete stránku Podpisy "
                    "a záznam o podpisu s časem a způsobem ověření každé strany.",
                ],
                notes=["PDF si uložte. Najdete ho i v aplikaci u dokumentu ke smlouvě."],
                organization=organization.name,
            ),
            organization,
        ),
        recipients,
        attachments=[(f"{title} - podepsáno.pdf", content, "application/pdf")],
        organization=organization,
        kind="signed_document",
        lease=lease,
    )


def _tenant_signer(request: SignatureRequest, user, signer_id=None) -> Signer:
    """The tenant (signer_id None) or a co-tenant signing in this portal account."""
    signers = request.signers.select_for_update().filter(
        role__in=[Signer.Role.TENANT, Signer.Role.CO_TENANT], tenant__user=user
    )
    if signer_id is None:
        signer = signers.filter(role=Signer.Role.TENANT).first()
    else:
        try:
            signer = signers.filter(pk=uuid.UUID(str(signer_id))).first()
        except ValueError:
            signer = None
    if signer is None:
        raise SigningError("Tento dokument podepisuje jiná osoba.", 403)
    if (
        signer.role == Signer.Role.CO_TENANT
        and signers.filter(role=Signer.Role.TENANT, status=Signer.Status.PENDING).exists()
    ):
        raise SigningError("Nejdřív dokument podepište za sebe.")
    return signer


def pending_tenant_signer(request: SignatureRequest, user) -> Signer | None:
    """Whose signature the portal asks for next: the tenant first, then the co-tenants."""
    signers = [
        s
        for s in request.signers.all()
        if s.role in (Signer.Role.TENANT, Signer.Role.CO_TENANT)
        and s.tenant
        and s.tenant.user_id == user.pk
        and s.status == Signer.Status.PENDING
    ]
    return min(signers, key=lambda s: (s.role != Signer.Role.TENANT, s.pk), default=None)


CO_TENANT_VERIFIED = "portál nájemníka, společný účet smlouvy"


def _mark(request, signer, user, verified_by: str, ip, user_agent: str) -> SignatureRequest:
    _check_open(request, signer)
    _verify_document(request)
    signer.status = Signer.Status.SIGNED
    signer.signed_at = timezone.now()
    signer.verified_by = verified_by
    signer.user = user
    if signer.role == Signer.Role.LANDLORD and user.get_full_name():
        signer.name = user.get_full_name()  # The name as it is when signing, not when requested.
    signer.ip_address = ip
    signer.user_agent = user_agent[:300]
    signer.save()
    _complete_if_done(request)
    return request


def _app_login(user) -> str:
    return f"přihlášení do aplikace ({user.get_username()})"


@transaction.atomic
def sign_as_landlord(request: SignatureRequest, user, ip, user_agent: str) -> SignatureRequest:
    request = SignatureRequest.objects.select_for_update().get(pk=request.pk)
    signer = request.signers.select_for_update().filter(role=Signer.Role.LANDLORD).first()
    if signer is None:
        raise SigningError("Tento dokument pronajímatel nepodepisuje.", 400)
    return _mark(request, signer, user, _app_login(user), ip, user_agent)


@transaction.atomic
def sign_as_tenant(
    request: SignatureRequest, user, ip, user_agent: str, signer_id=None
) -> SignatureRequest:
    request = SignatureRequest.objects.select_for_update().get(pk=request.pk)
    signer = _tenant_signer(request, user, signer_id)
    if signer.role == Signer.Role.CO_TENANT:
        verified = CO_TENANT_VERIFIED
    else:
        verified = f"přihlášení do portálu nájemníka ({user.email or user.get_username()})"
    request = _mark(request, signer, user, verified, ip, user_agent)
    notify.tenant_signed(signer, declined=False)
    return request


@transaction.atomic
def decline(
    request: SignatureRequest, user, reason: str, ip, user_agent: str, signer_id=None
) -> None:
    request = SignatureRequest.objects.select_for_update().get(pk=request.pk)
    signer = _tenant_signer(request, user, signer_id)
    _check_open(request, signer)
    signer.status = Signer.Status.DECLINED
    signer.declined_at = timezone.now()
    signer.decline_reason = reason.strip()[:2000]
    signer.user = user
    if signer.role == Signer.Role.LANDLORD and user.get_full_name():
        signer.name = user.get_full_name()  # The name as it is when signing, not when requested.
    signer.ip_address = ip
    signer.user_agent = user_agent[:300]
    signer.save()
    request.status = SignatureRequest.Status.DECLINED
    request.save(update_fields=["status"])
    notify.tenant_signed(signer, declined=True)
