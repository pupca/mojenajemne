"""E-mails of the app in one look: an HTML layout with a plain-text alternative.

Every e-mail is described by an `Email` (greeting, paragraphs, one button, notes) and rendered
by the same templates, so the modules that send mail only say what to tell the recipient.
Wrap a value in `b()` to show it in bold; all text is escaped, so names and titles from users
can never add markup.
"""

import re
from dataclasses import dataclass, field
from email.mime.image import MIMEImage

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import escape
from django.utils.safestring import mark_safe

_BOLD = re.compile("\x02(.*?)\x03", re.S)  # what b() puts around a value


def b(value) -> str:
    """The value in bold."""
    return "\x02" + str(value).replace("\x02", "").replace("\x03", "") + "\x03"


def app_url(path: str = "") -> str:
    """An absolute link into the app, e.g. app_url("/prehled")."""
    return settings.APP_BASE_URL.rstrip("/") + path


def password_days() -> int:
    return settings.PASSWORD_RESET_TIMEOUT // 86400


@dataclass
class Action:
    label: str
    url: str


@dataclass
class Email:
    subject: str
    paragraphs: list[str]
    action: Action | None = None
    notes: list[str] = field(default_factory=list)  # smaller text below the button
    preheader: str = ""  # shown by mail clients next to the subject
    organization: str = ""  # who the app writes for, in the footer
    greeting: str = "Dobrý den,"
    settings_url: str = ""  # "Nastavení upozornění" in the footer of optional e-mails
    # E-mails to tenants (#101): replies go to the landlord, whose contacts are in the footer.
    reply_to: str = ""
    contact: list[str] = field(default_factory=list)
    # A QR Platba code after the paragraphs (#130): a PNG sent inline with the e-mail.
    qr: "InlineImage | None" = None


@dataclass
class InlineImage:
    png: bytes
    alt: str
    cid: str = "qr-platba"


def _html(text: str) -> str:
    return mark_safe(_BOLD.sub(r"<strong>\1</strong>", escape(text)))


def _plain(text: str) -> str:
    return _BOLD.sub(r"\1", text)


def render(email: Email) -> tuple[str, str]:
    """Returns (plain text, HTML)."""
    site = settings.SITE_BASE_URL.rstrip("/")
    context = {
        "email": email,
        "site_url": site,
        "site_host": site.split("://", 1)[-1],
        "privacy_url": f"{site}/ochrana-osobnich-udaju",
        "preheader": _plain(email.preheader or email.paragraphs[0]),
    }
    html = render_to_string(
        "mailing/email.html",
        context
        | {
            "paragraphs": [_html(p) for p in email.paragraphs],
            "notes": [_html(n) for n in email.notes],
        },
    )
    text = render_to_string(
        "mailing/email.txt",
        context
        | {
            "paragraphs": [_plain(p) for p in email.paragraphs],
            "notes": [_plain(n) for n in email.notes],
        },
    )
    return text.strip() + "\n", html


def send(
    email: Email, to: list[str], attachments=(), *, organization=None, kind="", lease=None
) -> None:
    """Sends the e-mail; attachments are (filename, content, mimetype).

    Every attempt is recorded for the organization's list of sent e-mails (#44); a failure is
    recorded and raised again, so the caller decides whether it matters."""
    from notifications.models import SentEmail

    text, html = render(email)
    message = EmailMultiAlternatives(
        _plain(email.subject), text, None, to, reply_to=[email.reply_to] if email.reply_to else None
    )
    message.attach_alternative(html, "text/html")
    if email.qr:
        # multipart/related: mail clients show the image in the HTML, not as an attachment.
        message.mixed_subtype = "related"
        image = MIMEImage(email.qr.png, "png")
        image.add_header("Content-ID", f"<{email.qr.cid}>")
        image.add_header("Content-Disposition", "inline", filename=f"{email.qr.cid}.png")
        message.attach(image)
    for attachment in attachments:
        message.attach(*attachment)
    record = {
        "organization": organization,
        "lease": lease,
        "kind": kind,
        "recipients": ", ".join(to)[:1000],
        "subject": _plain(email.subject)[:300],
    }
    try:
        message.send()
    except Exception as exc:
        SentEmail.objects.create(
            **record, status=SentEmail.Status.FAILED, error=f"{type(exc).__name__}: {exc}"[:500]
        )
        raise
    SentEmail.objects.create(**record, status=SentEmail.Status.SENT)
