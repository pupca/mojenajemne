"""Fetch bank notices from the catch-all mailbox.

Each message is processed and then moved: to "Zpracovano" when stored (or already known), to
"Nerozpoznano" when it is not a notice of a supported bank or not for any organization. A crash
between the two steps only means the message is read again next time, which is harmless.
"""

import imaplib
import logging

from django.conf import settings

from . import services

log = logging.getLogger(__name__)

DONE = "Zpracovano"
FAILED = "Nerozpoznano"


def connect() -> imaplib.IMAP4:
    cls = imaplib.IMAP4_SSL if settings.BANK_IMAP_SSL else imaplib.IMAP4
    client = cls(settings.BANK_IMAP_HOST, settings.BANK_IMAP_PORT)
    client.login(settings.BANK_IMAP_USER, settings.BANK_IMAP_PASSWORD)
    return client


def _move(client, uid: bytes, folder: str) -> None:
    typ, _ = client.uid("MOVE", uid, folder)
    if typ != "OK":  # Servers without MOVE.
        client.uid("COPY", uid, folder)
        client.uid("STORE", uid, "+FLAGS", r"(\Deleted)")
        client.expunge()


def fetch(client=None) -> dict[str, int]:
    """Process every message in the folder. Returns counts for the log."""
    counts = {"new": 0, "known": 0, "failed": 0}
    if client is None:
        if not settings.BANK_IMAP_HOST:
            return counts
        client = connect()
    try:
        for folder in (DONE, FAILED):
            client.create(folder)  # "Already exists" is fine.
        client.select(settings.BANK_IMAP_FOLDER)
        _, data = client.uid("SEARCH", None, "ALL")
        for uid in (data[0] or b"").split():
            _, parts = client.uid("FETCH", uid, "(BODY.PEEK[])")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            if raw is None:
                continue
            try:
                _, created = services.ingest(raw)
            except services.BankError as exc:
                log.warning("Bank notice %s not processed: %s", uid.decode(), exc)
                services.record_rejected(raw, "imap", str(exc))
                counts["failed"] += 1
                _move(client, uid, FAILED)
                continue
            counts["new" if created else "known"] += 1
            _move(client, uid, DONE)
    finally:
        try:
            client.logout()
        except Exception:  # noqa: BLE001 - closing a broken connection
            pass
    return counts
