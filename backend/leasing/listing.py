"""Listing text for a vacant property, ready to paste into Facebook or a classifieds site.

The app does not publish anywhere itself: the manager copies the text and downloads the photos.
"""

import datetime as dt
from decimal import Decimal

from django.utils import timezone

from .models import Property

# "Pronájem bytu…", "Pronájem garáže…"
KIND_GENITIVE = {
    Property.Kind.FLAT: "bytu",
    Property.Kind.HOUSE: "domu",
    Property.Kind.GARAGE: "garáže",
    Property.Kind.PARKING: "parkovacího stání",
    Property.Kind.COMMERCIAL: "nebytového prostoru",
    Property.Kind.OTHER: "prostoru",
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


def listing_title(prop: Property) -> str:
    parts = [f"Pronájem {KIND_GENITIVE.get(prop.kind, 'prostoru')}"]
    details = [p for p in [prop.layout, area(prop.area) if prop.area else ""] if p]
    if details:
        parts[0] += " " + ", ".join(details)
    place = prop.address or prop.name
    return f"{parts[0]} – {place}"


def listing_text(prop: Property, today: dt.date | None = None) -> str:
    today = today or timezone.localdate()
    lines = [listing_title(prop), ""]
    if prop.asking_rent:
        price = f"Nájemné: {czk(prop.asking_rent)} měsíčně"
        if prop.asking_services:
            price += f" + zálohy na služby {czk(prop.asking_services)}"
        lines.append(price)
    if prop.available_from and prop.available_from > today:
        lines.append(f"Volné od: {date_cs(prop.available_from)}")
    else:
        lines.append("Volné: ihned")
    facts = []
    if prop.layout:
        facts.append(f"Dispozice: {prop.layout}")
    if prop.area:
        facts.append(f"Plocha: {area(prop.area)}")
    if prop.floor is not None:
        facts.append("Podlaží: přízemí" if prop.floor == 0 else f"Podlaží: {prop.floor}.")
    if facts:
        lines.append(" · ".join(facts))
    if prop.address:
        lines.append(f"Adresa: {prop.address}")
    if prop.description.strip():
        lines += ["", prop.description.strip()]
    lines += ["", "Máte zájem o prohlídku? Napište mi zprávu."]
    return "\n".join(lines)
