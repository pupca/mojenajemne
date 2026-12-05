"""The signed PDF: the original pages unchanged, followed by an audit page."""

import io
from pathlib import Path
from zoneinfo import ZoneInfo

from fpdf import FPDF
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

FONTS = Path(__file__).parent / "fonts"
PRAGUE = ZoneInfo("Europe/Prague")


class UnreadablePdf(Exception):
    pass


def check_readable(handle) -> None:
    """The original has to be a PDF we can append a page to (not encrypted, not broken)."""
    try:
        reader = PdfReader(handle)
        if reader.is_encrypted:
            raise UnreadablePdf("PDF je chráněné heslem.")
        if not reader.pages:
            raise UnreadablePdf("PDF nemá žádnou stránku.")
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise UnreadablePdf("PDF nejde přečíst.") from exc


def _when(value) -> str:
    return value.astimezone(PRAGUE).strftime("%-d. %-m. %Y %H:%M:%S") if value else "—"


def audit_page(request) -> bytes:
    document = request.document
    lease = document.lease
    pdf = FPDF(format="A4")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, 18)
    pdf.add_font("DejaVu", "", FONTS / "DejaVuSans.ttf")
    pdf.add_font("DejaVu", "B", FONTS / "DejaVuSans-Bold.ttf")
    pdf.add_page()
    width = pdf.epw

    def heading(text, size=11):
        pdf.set_font("DejaVu", "B", size)
        pdf.multi_cell(width, 7, text, align="L", new_x="LMARGIN", new_y="NEXT")

    def row(label, value):
        pdf.set_font("DejaVu", "B", 9)
        pdf.cell(48, 5.5, label)
        pdf.set_font("DejaVu", "", 9)
        pdf.multi_cell(width - 48, 5.5, value or "—", align="L", new_x="LMARGIN", new_y="NEXT")

    heading("Záznam o elektronickém podpisu", 16)
    pdf.ln(2)
    row("Dokument", document.title)
    row("Původní soubor", document.original_name)
    row("Otisk SHA-256", request.document_sha256)
    row("Pronajímatel", request.organization.name)
    row("Nemovitost", ", ".join(filter(None, [lease.property.name, lease.property.address])))
    creator = request.created_by
    row("Podpis vyžádal", creator.get_full_name() or creator.email if creator else "")
    row("Vyžádáno", _when(request.created_at))
    row("Dokončeno", _when(request.completed_at))

    for signer in request.signers.all():
        pdf.ln(4)
        heading(f"{signer.get_role_display()}: {signer.name}")
        row("E-mail", signer.email)
        row("Podepsáno", _when(signer.signed_at))
        row("Ověření", signer.verified_by)
        row("IP adresa", signer.ip_address or "")
        row("Prohlížeč", signer.user_agent)

    pdf.ln(6)
    pdf.set_font("DejaVu", "", 8)
    pdf.multi_cell(
        width,
        4.5,
        "Tuto stránku připojila aplikace Moje nájemné za stránky původního dokumentu, které "
        "zůstaly beze změny. Otisk SHA-256 patří původnímu souboru a byl ověřen před každým "
        "podpisem; každý podepisující viděl a podepsal stejný obsah.",
        align="L",
    )
    return bytes(pdf.output())


def signed_pdf(request) -> bytes:
    writer = PdfWriter()
    with request.document.file.open("rb") as handle:
        writer.append(PdfReader(io.BytesIO(handle.read())))
    writer.append(PdfReader(io.BytesIO(audit_page(request))))
    writer.add_metadata({"/Title": request.document.title, "/Producer": "Moje nájemné"})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
