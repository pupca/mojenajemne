"""Run: uv run --with pytest pytest infra/mail-forwarder"""

from email import message_from_bytes
from email.header import decode_header, make_header

from forward import notice, rewrite

RAW = (
    b"Return-Path: <bounce@example.test>\r\n"
    b"DKIM-Signature: v=1; a=rsa-sha256; d=example.test; s=x; b=abc\r\n"
    b"Message-ID: <1@example.test>\r\n"
    b"From: =?utf-8?q?Jana_Uk=C3=A1zkov=C3=A1?= <jana@example.test>\r\n"
    b"To: admin@mojenajemne.cz\r\n"
    b"Subject: Dotaz\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n"
    b"\r\n"
    b"Dobr\xc3\xbd den\r\n"
)


def header(msg, name):
    return str(make_header(decode_header(msg[name])))


def test_resent_from_own_domain_with_reply_to_sender():
    msg = message_from_bytes(rewrite(RAW, "preposlano@mojenajemne.cz", "owner@example.test"))
    assert header(msg, "From") == "Jana Ukázková přes Moje nájemné <preposlano@mojenajemne.cz>"
    assert "jana@example.test" in header(msg, "Reply-To")
    assert msg["To"] == "admin@mojenajemne.cz"
    for name in ("DKIM-Signature", "Return-Path", "Message-ID"):
        assert msg[name] is None
    assert msg.get_payload(decode=True).decode().strip() == "Dobrý den"
    assert msg["Subject"] == "Dotaz"


def test_existing_reply_to_kept_and_spam_marked():
    raw = RAW.replace(b"Subject:", b"Reply-To: other@example.test\r\nSubject:")
    msg = message_from_bytes(
        rewrite(raw, "preposlano@mojenajemne.cz", "owner@example.test", spam=True)
    )
    assert msg["Reply-To"] == "other@example.test"
    assert msg["Subject"] == "[SPAM?] Dotaz"


def test_message_without_from():
    raw = b"To: admin@mojenajemne.cz\r\nSubject: x\r\n\r\nbody\r\n"
    msg = message_from_bytes(rewrite(raw, "preposlano@mojenajemne.cz", "owner@example.test"))
    assert "Neznámý odesílatel" in header(msg, "From")
    assert msg["Reply-To"] is None


def test_notice_for_large_message():
    msg = message_from_bytes(
        notice(
            20 * 1024 * 1024, "mail/abc", "jana@example.test", "Fotky", "preposlano@mojenajemne.cz"
        )
    )
    assert "mail/abc" in msg.get_payload(decode=True).decode()
    assert header(msg, "Subject") == "Nepřeposlaná zpráva: Fotky"
