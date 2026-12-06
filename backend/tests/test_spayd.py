"""QR Platba (SPAYD 1.0, qr-platba.cz): what bank apps read (#68)."""

import datetime as dt
import re

from core.bank import normalize_iban, spayd

# The keys the format defines (and X- extensions); values must not contain '*'.
KEYS = {"ACC", "ALT-ACC", "AM", "CC", "RF", "RN", "DT", "PT", "MSG", "CRC32", "NT", "NTA"}


def parse(value: str) -> dict[str, str]:
    header, version, *fields = value.split("*")
    assert (header, version) == ("SPD", "1.0"), "a bank app needs the SPD*1.0 header"
    pairs = dict(field.split(":", 1) for field in fields)
    assert all(k in KEYS or k.startswith("X-") for k in pairs), pairs
    return pairs


def test_a_string_bank_apps_accept():
    value = spayd(
        "1033037082/3030",
        70_000,
        "1234",
        "Najem Testovací Nemovitost * Žluťoučký kůň",
        due_date=dt.date(2026, 12, 15),
    )
    assert value.isascii()
    pairs = parse(value)
    assert normalize_iban(pairs["ACC"]) == "CZ6030300000001033037082"
    assert re.fullmatch(r"\d{1,7}\.\d{2}", pairs["AM"]) and pairs["AM"] == "700.00"
    assert pairs["CC"] == "CZK" and pairs["DT"] == "20261215"
    assert pairs["MSG"] == "Najem Testovaci Nemovitost Zlutoucky kun"
    assert pairs["X-VS"] == "1234"


def test_without_amount_or_message():
    pairs = parse(spayd("19-2000145399/0800", 0))
    assert set(pairs) == {"ACC", "CC"}
    assert len(spayd("19-2000145399/0800", 100, message="x" * 80).split("MSG:")[1]) == 60
