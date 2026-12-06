"""Czech bank account numbers, IBAN and the QR payment string (SPAYD / QR Platba)."""

import re
import unicodedata

_ACCOUNT = re.compile(r"^(?:(\d{1,6})-)?(\d{2,10})/(\d{4})$")
_WEIGHTS = [6, 3, 7, 9, 10, 5, 8, 4, 2, 1]


class BankAccountError(ValueError):
    pass


def _mod11_ok(digits: str) -> bool:
    padded = digits.rjust(10, "0")
    return sum(int(d) * w for d, w in zip(padded, _WEIGHTS, strict=True)) % 11 == 0


def czech_account_to_iban(account: str) -> str:
    """'19-2000145399/0800' -> 'CZ6508000000192000145399'."""
    value = account.replace(" ", "")
    if value.upper().startswith("CZ"):
        return normalize_iban(value)
    match = _ACCOUNT.match(value)
    if not match:
        raise BankAccountError("Číslo účtu musí mít tvar [předčíslí-]číslo/kód banky.")
    prefix, number, bank = match.group(1) or "", match.group(2), match.group(3)
    if not _mod11_ok(prefix) or not _mod11_ok(number):
        raise BankAccountError("Číslo účtu neprošlo kontrolou modulo 11.")
    bban = bank + prefix.rjust(6, "0") + number.rjust(10, "0")
    check = 98 - int(bban + "123500") % 97  # C=12, Z=35, then "00"
    return f"CZ{check:02d}{bban}"


def normalize_iban(iban: str) -> str:
    value = iban.replace(" ", "").upper()
    rearranged = value[4:] + value[:4]
    numeric = "".join(str(int(ch, 36)) for ch in rearranged)
    if len(value) != 24 or not value.startswith("CZ") or int(numeric) % 97 != 1:
        raise BankAccountError("Neplatný český IBAN.")
    return value


def spayd(
    account: str,
    amount_halere: int,
    variable_symbol: str = "",
    message: str = "",
    due_date=None,
) -> str:
    """Build the QR Platba string (SPAYD 1.0, qr-platba.cz), e.g.
    SPD*1.0*ACC:CZ..*AM:8000.00*CC:CZK*MSG:Najem Byt 2B*X-VS:123.

    The header is SPD (#68: SPA was refused by every bank app). The message is plain ASCII:
    some banks cannot read diacritics in it."""
    parts = ["SPD", "1.0", f"ACC:{czech_account_to_iban(account)}"]
    if amount_halere > 0:
        parts.append(f"AM:{amount_halere // 100}.{amount_halere % 100:02d}")
    parts.append("CC:CZK")
    if due_date:
        parts.append(f"DT:{due_date:%Y%m%d}")
    if message:
        ascii_only = unicodedata.normalize("NFKD", message).encode("ascii", "ignore").decode()
        clean = " ".join(ascii_only.replace("*", " ").split())[:60]
        parts.append(f"MSG:{clean}")
    if variable_symbol:
        parts.append(f"X-VS:{variable_symbol}")
    return "*".join(parts)
