"""Air Bank notice „Zvýšení/Snížení zůstatku na účtu …" (plain text from info@airbank.cz).

Template verified on a real notice (5. 12. 2026); the sample in the tests is synthetic:

    zůstatek na účtu Běžný účet číslo 1000000005/3030 se zvýšil o částku 1,00 CZK. ...
    Příchozí úhrada z účtu Jméno Protistrany číslo 2000145399/0300
    Částka: 1,00 CZK
    Datum zaúčtování: 05.12.2026
    Variabilní symbol: 2026002        (missing when the payer left it empty)
    Kód transakce: 100000000001

Outgoing payments say „se snížil" and „Odchozí úhrada na účet …". The direction comes from the
subject first, so a quoted older notice in the body cannot flip it.
"""

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass

DOMAIN = "airbank.cz"


class NotRecognized(Exception):
    pass


@dataclass
class Notice:
    direction: str  # "in" | "out"
    amount: int  # haléře, positive
    currency: str
    booked_on: dt.date
    own_account: str
    counter_account: str
    counter_name: str
    variable_symbol: str
    bank_reference: str


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _amount(text: str) -> int:
    """'9 500,00' -> 950000 haléřů, without floats."""
    whole, _, cents = re.sub(r"[\s .]", "", text).partition(",")
    return int(whole) * 100 + int((cents + "00")[:2])


def parse(subject: str, body: str) -> Notice:
    s = fold(subject).lower()
    if "zvyseni zustatku" in s:
        direction = "in"
    elif "snizeni zustatku" in s:
        direction = "out"
    else:
        raise NotRecognized("Předmět neodpovídá avízu Air Bank o změně zůstatku.")
    body = unicodedata.normalize("NFC", body.replace("\r\n", "\n"))
    text = fold(body)  # Same length as body: Czech letters fold one to one.

    own = re.search(r"zustatek\s+na\s+uctu.*?cislo\s+([0-9\-]+/[0-9]{4})", text, re.I | re.S)
    amount = re.search(r"^\s*Castka:\s*([0-9][0-9  .]*,[0-9]{2})\s*([A-Z]{3})", text, re.I | re.M)
    booked = re.search(r"Datum\s+zauctovani:\s*(\d{1,2})\.(\d{1,2})\.(\d{4})", text, re.I)
    if not (own and amount and booked):
        raise NotRecognized("V avízu chybí účet, částka nebo datum zaúčtování.")

    pattern = (
        r"Prichozi\s+uhrada\s+z\s+uctu\s+(.+?)\s+cislo\s+([0-9\-]+/[0-9]{4})"
        if direction == "in"
        else r"Odchozi\s+uhrada\s+na\s+ucet\s+(.+?)\s+cislo\s+([0-9\-]+/[0-9]{4})"
    )
    counter = re.search(pattern, text, re.I)
    name = ""
    if counter:  # The name with its diacritics, from the same position in the original text.
        name = body[counter.start(1) : counter.end(1)].strip()
    vs = re.search(r"Variabilni\s+symbol:\s*([0-9]{1,10})\b", text, re.I)
    ref = re.search(r"Kod\s+transakce:\s*([0-9A-Za-z]+)", text, re.I)
    day, month, year = (int(x) for x in booked.groups())
    return Notice(
        direction=direction,
        amount=_amount(amount[1]),
        currency=amount[2].upper(),
        booked_on=dt.date(year, month, day),
        own_account=own[1],
        counter_account=counter[2] if counter else "",
        counter_name=name,
        variable_symbol=vs[1] if vs else "",
        bank_reference=ref[1] if ref else "",
    )
