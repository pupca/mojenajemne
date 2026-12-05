"""Synthetic Air Bank notices (the layout of a real one, made-up people, accounts and amounts),
DKIM-signed with a test key that only these tests trust."""

import base64
from email.header import Header

import dkim
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=1024)
PRIVATE = _KEY.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.TraditionalOpenSSL,
    serialization.NoEncryption(),
)
_PUBLIC = base64.b64encode(
    _KEY.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
)


def dns(name, timeout=5):
    """The test 'DNS': only ab._domainkey.airbank.cz has a key."""
    if name == b"ab._domainkey.airbank.cz.":
        return b"v=DKIM1; k=rsa; p=" + _PUBLIC
    return None


OWN = "19-2000145399/0800"  # Synthetic (ČNB documentation example), as in the pilot fixture.


def notice_body(
    *,
    direction="in",
    amount="28 000,00",
    vs="2026002",
    ref="100000000001",
    counter="Jana Nováková",
    counter_account="2000145399/0300",
    own=OWN,
    booked="05.12.2026",
):
    verb, line = (
        ("zvýšil", f"Příchozí úhrada z účtu {counter} číslo {counter_account}")
        if direction == "in"
        else ("snížil", f"Odchozí úhrada na účet {counter} číslo {counter_account}")
    )
    lines = [
        "Dobrý den,",
        "",
        f"zůstatek na účtu Běžný účet číslo {own} se {verb} o částku {amount} CZK. "
        f"Dostupný zůstatek k {booked} v 21:08 je 99 999,00 CZK.",
        "",
        "Pro úplnost uvádíme detaily této úhrady:",
        "",
        line,
        f"Částka: {amount} CZK",
        f"Datum zaúčtování: {booked}",
    ]
    if vs:
        lines.append(f"Variabilní symbol: {vs}")
    lines += [f"Kód transakce: {ref}", "", "Vaše Air Bank", ""]
    return "\n".join(lines)


def notice(
    to,
    *,
    message_id="<n1@localhost.localdomain>",
    sign=True,
    sender="info@airbank.cz",
    tamper=False,
    **body,
) -> bytes:
    direction = body.get("direction", "in")
    subject = (
        "Zvýšení zůstatku na účtu Běžný účet"
        if direction == "in"
        else ("Snížení zůstatku na účtu Běžný účet")
    )
    headers = (
        f"Date: Sat, 5 Dec 2026 21:09:02 +0100\r\nTo: {to}\r\nFrom: Air Bank<{sender}>\r\n"
        f"Subject: {Header(subject, 'utf-8').encode()}\r\nMessage-ID: {message_id}\r\n"
        "MIME-Version: 1.0\r\nContent-Transfer-Encoding: 8bit\r\n"
        'Content-Type: text/plain; charset="utf-8"\r\n\r\n'
    )
    raw = headers.encode() + notice_body(**body).replace("\n", "\r\n").encode()
    if sign:
        signature = dkim.sign(
            raw,
            b"ab",
            b"airbank.cz",
            PRIVATE,
            include_headers=[b"Date", b"To", b"From", b"Subject"],
        )
        raw = signature + raw
    if tamper:  # Changed after signing, e.g. the amount.
        raw = raw.replace(b"28 000,00", b"38 000,00")
    return raw
