"""Czech bank account numbers: compare them regardless of spaces, leading zeros and IBAN form."""

import re

ACCOUNT = re.compile(r"^(?:(?P<prefix>\d+)-)?(?P<number>\d+)/(?P<bank>\d{4})$")
# CZkk BBBB PPPPPP NNNNNNNNNN: bank code, prefix and number, zero-padded.
IBAN = re.compile(r"^CZ(?P<check>\d{2})(?P<bank>\d{4})(?P<prefix>\d{6})(?P<number>\d{10})$")


def _iban_valid(compact: str) -> bool:
    moved = compact[4:] + compact[:4]
    digits = "".join(str(int(ch, 36)) for ch in moved)
    return int(digits) % 97 == 1


def normalize(value: str) -> str:
    """'000019-2000145399 / 0800' or 'CZ65 0800 0000 1920 0014 5399' -> '19-2000145399/0800'.

    Anything else stays as typed (without spaces)."""
    compact = re.sub(r"\s+", "", value or "")
    iban = IBAN.match(compact.upper())
    if iban and _iban_valid(compact.upper()):
        prefix = iban["prefix"].lstrip("0")
        number = iban["number"].lstrip("0") or "0"
        return f"{prefix + '-' if prefix else ''}{number}/{iban['bank']}"
    match = ACCOUNT.match(compact)
    if not match:
        return compact
    prefix = (match["prefix"] or "").lstrip("0")
    number = match["number"].lstrip("0") or "0"
    if len(prefix) > 6 or len(number) > 10:
        return compact
    return f"{prefix + '-' if prefix else ''}{number}/{match['bank']}"
