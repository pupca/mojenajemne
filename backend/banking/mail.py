"""Reading a raw bank notice e-mail: text, identity of the sender and who it was sent to.

A notice is untrusted input. The bank is recognised by a valid DKIM signature of its domain,
never by the From header alone, and the organization by the random address it was sent to.
"""

import email
import hashlib
import re
from dataclasses import dataclass, field
from email import policy
from email.utils import getaddresses

import dkim
from django.conf import settings


@dataclass
class Mail:
    raw: bytes
    subject: str
    text: str
    message_id: str
    sender_domain: str = ""
    recipients: list[str] = field(default_factory=list)
    signed_by: set[str] = field(default_factory=set)  # Domains with a valid DKIM signature.

    @property
    def source_key(self) -> str:
        return self.message_id or "sha256:" + hashlib.sha256(self.raw).hexdigest()


def verified_domains(raw: bytes, dnsfunc=None) -> set[str]:
    """Every DKIM-Signature that verifies (forwarding services may add their own)."""
    count = len(re.findall(rb"^DKIM-Signature:", raw, re.I | re.M))
    domains = set()
    for idx in range(count):
        checker = dkim.DKIM(raw)
        try:
            ok = checker.verify(idx=idx, dnsfunc=dnsfunc) if dnsfunc else checker.verify(idx=idx)
        except Exception:  # Malformed signature or DNS failure: simply not verified.
            ok = False
        if ok and checker.domain:
            domains.add(checker.domain.decode().lower())
    return domains


def _text(message) -> str:
    part = message.get_body(preferencelist=("plain",))
    if part is None:
        return ""
    try:
        return part.get_content()
    except (LookupError, UnicodeDecodeError):
        payload = part.get_payload(decode=True) or b""
        return payload.decode("utf-8", errors="replace")


def read(raw: bytes, dnsfunc=None) -> Mail:
    message = email.message_from_bytes(raw, policy=policy.default)
    headers = []
    for name in ("Delivered-To", "X-Original-To", "To", "Cc"):
        headers.extend(str(v) for v in message.get_all(name, []))
    recipients = [addr.lower() for _, addr in getaddresses(headers) if addr]
    senders = [addr.lower() for _, addr in getaddresses([str(message.get("From", ""))]) if addr]
    return Mail(
        raw=raw,
        subject=str(message.get("Subject", "")),
        text=_text(message),
        message_id=str(message.get("Message-ID", "")).strip()[:290],
        sender_domain=senders[0].rpartition("@")[2] if senders else "",
        recipients=recipients,
        signed_by=verified_domains(raw, dnsfunc),
    )


def inbound_tokens(mail: Mail) -> list[str]:
    """Local parts of recipients at our notice domain, e.g. k7x2p9mq@avize.example."""
    domain = "@" + settings.INBOUND_EMAIL_DOMAIN.lower()
    return [addr[: -len(domain)] for addr in mail.recipients if addr.endswith(domain)]
