"""Listing text for a vacant unit, ready to paste into Facebook or a classifieds site.

The app does not publish anywhere itself: the manager copies the text and downloads the photos.
"""

import datetime as dt
from decimal import Decimal

from django.utils import timezone

from .models import Unit

# "Pronájem bytu…", "Pronájem garáže…"
KIND_GENITIVE = {
    Unit.Kind.FLAT: "bytu",
    Unit.Kind.GARAGE: "garáže",
    Unit.Kind.PARKING: "parkovacího stání",
    Unit.Kind.COMMERCIAL: "nebytového prostoru",
    Unit.Kind.OTHER: "prostoru",
}

NBSP = " "


def czk(halere: int) -> str:
    whole, cents = divmod(halere, 100)
    text = f"{whole:,}".replace(",", NBSP)
    if cents:
        text += f",{cents:02d}"
    return f"{text}{NBSP}Kč"


def area(value: Decimal) -> str:
    text = f"{value:f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{text}{NBSP}m²"


def date_cs(value: dt.date) -> str:
    return f"{value.day}. {value.month}. {value.year}"


def listing_title(unit: Unit) -> str:
    parts = [f"Pronájem {KIND_GENITIVE.get(unit.kind, 'prostoru')}"]
    details = [p for p in [unit.layout, area(unit.area) if unit.area else ""] if p]
    if details:
        parts[0] += " " + ", ".join(details)
    place = unit.property.address or unit.property.name
    return f"{parts[0]} – {place}"


def listing_text(unit: Unit, today: dt.date | None = None) -> str:
    today = today or timezone.localdate()
    lines = [listing_title(unit), ""]
    if unit.asking_rent:
        price = f"Nájemné: {czk(unit.asking_rent)} měsíčně"
        if unit.asking_services:
            price += f" + zálohy na služby {czk(unit.asking_services)}"
        lines.append(price)
    if unit.available_from and unit.available_from > today:
        lines.append(f"Volné od: {date_cs(unit.available_from)}")
    else:
        lines.append("Volné: ihned")
    facts = []
    if unit.layout:
        facts.append(f"Dispozice: {unit.layout}")
    if unit.area:
        facts.append(f"Plocha: {area(unit.area)}")
    if unit.floor is not None:
        facts.append("Podlaží: přízemí" if unit.floor == 0 else f"Podlaží: {unit.floor}.")
    if facts:
        lines.append(" · ".join(facts))
    if unit.property.address:
        lines.append(f"Adresa: {unit.property.address}")
    if unit.description.strip():
        lines += ["", unit.description.strip()]
    lines += ["", "Máte zájem o prohlídku? Napište mi zprávu."]
    return "\n".join(lines)
