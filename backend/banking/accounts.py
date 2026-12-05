"""Czech bank account numbers: compare them regardless of spaces and leading zeros."""

import re

ACCOUNT = re.compile(r"^(?:(?P<prefix>\d+)-)?(?P<number>\d+)/(?P<bank>\d{4})$")


def normalize(value: str) -> str:
    """'000019-2000145399 / 0800' -> '19-2000145399/0800'; anything else stays as typed."""
    compact = re.sub(r"\s+", "", value or "")
    match = ACCOUNT.match(compact)
    if not match:
        return compact
    prefix = (match["prefix"] or "").lstrip("0")
    number = match["number"].lstrip("0") or "0"
    if len(prefix) > 6 or len(number) > 10:
        return compact
    return f"{prefix + '-' if prefix else ''}{number}/{match['bank']}"
