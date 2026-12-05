"""Signature workflow. Every state change runs in a transaction with the request row locked."""

import datetime as dt
import hashlib
import secrets

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.mail import EmailMessage, send_mail
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from leasing.models import LeaseDocument

from . import pdf
from .models import SignatureRequest, Signer, new_token, sha256

CODE_TTL = dt.timedelta(minutes=10)
CODE_COOLDOWN = dt.timedelta(seconds=60)
MAX_CODE_ATTEMPTS = 5
MAX_CODES = 10
LINK_TTL = dt.timedelta(days=30)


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


def signing_link(token: str) -> str:
    return f"{settings.APP_BASE_URL.rstrip('/')}/podpis/{token}"


def _code_hash(signer: Signer, code: str) -> str:
    return sha256(f"{signer.pk}:{code}")


def _send_link(signer: Signer, token: str) -> None:
    document = signer.request.document
    organization = signer.request.organization.name
    body = (
        f"Dobrý den,\n\n{organization} vás žádá o podpis dokumentu „{document.title}“ "
        f"k nájmu {document.lease.property.name}.\n\n"
        f"Dokument si přečtěte a podepište zde:\n{signing_link(token)}\n\n"
        "Podpis potvrdíte jednorázovým kódem, který vám pošleme e-mailem. "
        f"Odkaz platí {LINK_TTL.days} dní a je určený jen vám.\n"
    )
    send_mail(f"Žádost o podpis: {document.title}", body, None, [signer.email])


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


@transaction.atomic
def request_signature(document: LeaseDocument, user, landlord_signs: bool) -> SignatureRequest:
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
    contact = document.lease.contact
    if contact is None or not contact.email:
        raise SigningError("Kontaktní osoba smlouvy nemá e-mail. Doplňte ho u nájemníka.", 400)
    request = SignatureRequest.objects.create(
        organization=document.organization,
        document=document,
        document_sha256=file_sha256(document),
        created_by=user,
    )
    token, token_hash = new_token()
    tenant_signer = Signer.objects.create(
        request=request,
        role=Signer.Role.TENANT,
        tenant=contact,
        name=contact.name,
        email=contact.email,
        token_hash=token_hash,
        link_sent_at=timezone.now(),
    )
    if landlord_signs:
        Signer.objects.create(
            request=request,
            role=Signer.Role.LANDLORD,
            user=user,
            name=user.get_full_name() or user.email or user.get_username(),
            email=user.email,
        )
    transaction.on_commit(lambda: _send_link(tenant_signer, token))
    return request


@transaction.atomic
def resend_link(request: SignatureRequest) -> None:
    request = SignatureRequest.objects.select_for_update().get(pk=request.pk)
    if request.status != SignatureRequest.Status.PENDING:
        raise SigningError("Žádost už není otevřená.")
    signer = request.signers.filter(role=Signer.Role.TENANT, status=Signer.Status.PENDING).first()
    if signer is None:
        raise SigningError("Nájemník už podepsal.")
    # Only the hash is stored, so a new link replaces the old one.
    token, signer.token_hash = new_token()
    signer.link_sent_at = timezone.now()
    signer.code_hash = ""
    signer.save(update_fields=["token_hash", "link_sent_at", "code_hash"])
    transaction.on_commit(lambda: _send_link(signer, token))


@transaction.atomic
def mark_signed(document: LeaseDocument, user, signed_on=None, note: str = "") -> SignatureRequest:
    """The uploaded file is already signed (on paper or elsewhere): record it and lock it."""
    document = LeaseDocument.objects.select_for_update().get(pk=document.pk)
    if is_locked(document):
        raise SigningError("Dokument už čeká na podpis nebo je podepsaný.")
    now = timezone.now()
    return SignatureRequest.objects.create(
        organization=document.organization,
        document=document,
        method=SignatureRequest.Method.EXTERNAL,
        status=SignatureRequest.Status.COMPLETED,
        document_sha256=file_sha256(document),
        created_by=user,
        completed_at=now,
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
    request.signers.update(token_hash="", code_hash="")


def signer_by_token(token: str) -> Signer | None:
    if not token:
        return None
    signer = (
        Signer.objects.select_related("request__organization", "request__document__lease__property")
        .filter(token_hash=sha256(token))
        .first()
    )
    if signer is None or timezone.now() - signer.link_sent_at > LINK_TTL:
        return None
    return signer


def _locked(signer: Signer) -> tuple[SignatureRequest, Signer]:
    request = SignatureRequest.objects.select_for_update().get(pk=signer.request_id)
    return request, Signer.objects.select_for_update().get(pk=signer.pk)


def _check_open(request: SignatureRequest, signer: Signer) -> None:
    if request.status == SignatureRequest.Status.CANCELLED:
        raise SigningError("Žádost o podpis byla zrušena.", 410)
    if signer.status == Signer.Status.SIGNED:
        raise SigningError("Dokument už jste podepsali.")
    if request.status != SignatureRequest.Status.PENDING or signer.status != Signer.Status.PENDING:
        raise SigningError("Žádost o podpis už není otevřená.")


@transaction.atomic
def send_code(signer: Signer) -> None:
    request, signer = _locked(signer)
    _check_open(request, signer)
    now = timezone.now()
    if signer.code_sent_at and now - signer.code_sent_at < CODE_COOLDOWN:
        raise SigningError("Kód jsme právě poslali. Nový si můžete vyžádat za minutu.", 429)
    if signer.codes_sent >= MAX_CODES:
        raise SigningError("Poslali jsme už příliš mnoho kódů. Kontaktujte pronajímatele.", 429)
    code = f"{secrets.randbelow(1_000_000):06d}"
    signer.code_hash = _code_hash(signer, code)
    signer.code_expires_at = now + CODE_TTL
    signer.code_attempts = 0
    signer.codes_sent += 1
    signer.code_sent_at = now
    signer.save()
    email = signer.email
    title = request.document.title
    transaction.on_commit(
        lambda: send_mail(
            f"Kód pro podpis: {code}",
            f"Váš kód pro podpis dokumentu „{title}“ je {code}.\n"
            f"Platí {int(CODE_TTL.total_seconds() // 60)} minut. Kód nikomu nesdělujte.\n",
            None,
            [email],
        )
    )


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
    transaction.on_commit(lambda: _send_signed(title, content, recipients))


def _send_signed(title: str, content: bytes, recipients: list[str]) -> None:
    if not recipients:
        return
    message = EmailMessage(
        f"Podepsáno: {title}",
        f"Dobrý den,\n\ndokument „{title}“ podepsali všichni. Podepsané PDF se záznamem "
        "o podpisu je v příloze.\n",
        to=recipients,
    )
    message.attach(f"{title} - podepsáno.pdf", content, "application/pdf")
    message.send()


@transaction.atomic
def sign_with_code(signer: Signer, code: str, ip: str | None, user_agent: str) -> SignatureRequest:
    request, signer = _locked(signer)
    _check_open(request, signer)
    if not signer.code_hash or not signer.code_expires_at:
        raise SigningError("Nejdřív si nechte poslat kód.", 400)
    if timezone.now() > signer.code_expires_at:
        raise SigningError("Platnost kódu vypršela. Nechte si poslat nový.", 400)
    if signer.code_attempts >= MAX_CODE_ATTEMPTS:
        raise SigningError("Příliš mnoho pokusů. Nechte si poslat nový kód.", 429)
    if not secrets.compare_digest(_code_hash(signer, code.strip()), signer.code_hash):
        raise WrongCode()
    _verify_document(request)
    signer.status = Signer.Status.SIGNED
    signer.signed_at = timezone.now()
    signer.verified_by = "e-mailový kód"
    signer.ip_address = ip
    signer.user_agent = user_agent[:300]
    signer.code_hash = ""
    signer.save()
    _complete_if_done(request)
    return request


class WrongCode(SigningError):
    def __init__(self):
        super().__init__("Kód nesouhlasí.", 400)


def sign(signer: Signer, code: str, ip: str | None, user_agent: str) -> SignatureRequest:
    """Entry point for the API: a wrong code counts as an attempt even though the signing
    transaction rolls back."""
    try:
        return sign_with_code(signer, code, ip, user_agent)
    except WrongCode:
        Signer.objects.filter(pk=signer.pk).update(code_attempts=F("code_attempts") + 1)
        raise


@transaction.atomic
def sign_as_landlord(request: SignatureRequest, user, ip, user_agent: str) -> SignatureRequest:
    request = SignatureRequest.objects.select_for_update().get(pk=request.pk)
    signer = request.signers.select_for_update().filter(role=Signer.Role.LANDLORD).first()
    if signer is None:
        raise SigningError("Tento dokument pronajímatel nepodepisuje.", 400)
    _check_open(request, signer)
    _verify_document(request)
    signer.status = Signer.Status.SIGNED
    signer.signed_at = timezone.now()
    signer.verified_by = f"přihlášení do aplikace ({user.get_username()})"
    signer.user = user
    signer.ip_address = ip
    signer.user_agent = user_agent[:300]
    signer.save()
    _complete_if_done(request)
    return request


@transaction.atomic
def decline(signer: Signer, reason: str, ip, user_agent: str) -> None:
    request, signer = _locked(signer)
    _check_open(request, signer)
    signer.status = Signer.Status.DECLINED
    signer.declined_at = timezone.now()
    signer.decline_reason = reason.strip()[:2000]
    signer.ip_address = ip
    signer.user_agent = user_agent[:300]
    signer.code_hash = ""
    signer.save()
    request.status = SignatureRequest.Status.DECLINED
    request.save(update_fields=["status"])
