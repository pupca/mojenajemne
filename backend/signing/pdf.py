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


# In documents the legal term is "nájemce" (the app says "nájemník").
ROLE = {"landlord": "Pronajímatel", "tenant": "Nájemce"}
INK = (24, 52, 120)  # Signature ink.
STAMP = (31, 107, 74)
MUTED = (100, 108, 104)


def _date(value) -> str:
    return value.astimezone(PRAGUE).strftime("%-d. %-m. %Y v %H:%M") if value else "—"


def _new_pdf() -> FPDF:
    pdf = FPDF(format="A4")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, 18)
    pdf.add_font("DejaVu", "", FONTS / "DejaVuSans.ttf")
    pdf.add_font("DejaVu", "B", FONTS / "DejaVuSans-Bold.ttf")
    pdf.add_font("Signature", "", FONTS / "DejaVuSerif-Italic.ttf")
    pdf.set_title("Podpisy")
    return pdf


def _signature_block(pdf: FPDF, signer, x: float, y: float, w: float) -> None:
    pdf.set_xy(x, y)
    pdf.set_text_color(*MUTED)
    pdf.set_font("DejaVu", "B", 8)
    pdf.cell(w, 5, ROLE.get(signer.role, signer.get_role_display()).upper())
    # The "handwritten" name, fitted to the block width.
    size = 26
    pdf.set_font("Signature", "", size)
    while pdf.get_string_width(signer.name) > w - 4 and size > 12:
        size -= 1
        pdf.set_font("Signature", "", size)
    pdf.set_text_color(*INK)
    pdf.set_xy(x + 2, y + 10)
    pdf.cell(w - 4, 14, signer.name)
    pdf.set_draw_color(*MUTED)
    pdf.set_line_width(0.3)
    pdf.line(x, y + 27, x + w, y + 27)
    pdf.set_text_color(20, 24, 22)
    pdf.set_xy(x, y + 29)
    pdf.set_font("DejaVu", "B", 10)
    pdf.cell(w, 5.5, signer.name)
    pdf.set_xy(x, y + 35)
    pdf.set_font("DejaVu", "", 8.5)
    pdf.set_text_color(*MUTED)
    pdf.cell(w, 4.5, f"Podepsáno elektronicky {_date(signer.signed_at)}")
    # Stamp.
    pdf.set_draw_color(*STAMP)
    pdf.set_text_color(*STAMP)
    pdf.set_line_width(0.6)
    pdf.rect(x, y + 43, 62, 13, style="D", round_corners=True, corner_radius=2)
    pdf.set_xy(x + 3, y + 45)
    pdf.set_font("DejaVu", "B", 9)
    pdf.cell(56, 4.5, "✓ PODEPSÁNO ELEKTRONICKY")
    pdf.set_xy(x + 3, y + 50)
    pdf.set_font("DejaVu", "", 7)
    method = "přihlášení do portálu" if signer.role == "tenant" else "přihlášení do aplikace"
    pdf.cell(56, 4, f"Ověřeno: {method}")
    pdf.set_text_color(20, 24, 22)


def _signatures_page(pdf: FPDF, request) -> None:
    document = request.document
    lease = document.lease
    pdf.add_page()
    width = pdf.epw
    pdf.set_font("DejaVu", "B", 20)
    pdf.cell(width, 10, "Podpisy", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", "", 10)
    pdf.set_text_color(*MUTED)
    place = ", ".join(filter(None, [lease.property.name, lease.property.address]))
    pdf.multi_cell(
        width, 5.5, f"{document.title}\n{place}", align="L", new_x="LMARGIN", new_y="NEXT"
    )
    pdf.ln(2)
    pdf.set_font("DejaVu", "", 9)
    pdf.multi_cell(
        width,
        5,
        "Smluvní strany podepsaly tento dokument elektronicky. Podrobný záznam o podpisu "
        "(časy, ověření, otisk dokumentu) je na následující straně.",
        align="L",
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.set_text_color(20, 24, 22)
    order = {"landlord": 0, "tenant": 1}
    signers = sorted(request.signers.all(), key=lambda s: (order.get(s.role, 9), s.pk))
    gap, column = 12, (width - 12) / 2
    top = pdf.get_y() + 12
    for index, signer in enumerate(signers):
        row, col = divmod(index, 2)
        _signature_block(pdf, signer, pdf.l_margin + col * (column + gap), top + row * 70, column)
    pdf.set_y(top + 70 * ((len(signers) + 1) // 2))


def _audit_page(pdf: FPDF, request) -> None:
    document = request.document
    lease = document.lease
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
    row("Podpis vyžádal", (creator.get_full_name() or creator.email) if creator else "")
    row("Vyžádáno", _when(request.created_at))
    row("Dokončeno", _when(request.completed_at))

    for signer in request.signers.all():
        pdf.ln(4)
        heading(f"{ROLE.get(signer.role, signer.get_role_display())}: {signer.name}")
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
        "Tyto stránky připojila aplikace Moje nájemné za stránky původního dokumentu, které "
        "zůstaly beze změny. Otisk SHA-256 patří původnímu souboru a byl ověřen před každým "
        "podpisem; každý podepisující viděl a podepsal stejný obsah.",
        align="L",
    )


def signature_pages(request) -> bytes:
    pdf = _new_pdf()
    _signatures_page(pdf, request)
    _audit_page(pdf, request)
    return bytes(pdf.output())


def signed_pdf(request) -> bytes:
    writer = PdfWriter()
    with request.document.file.open("rb") as handle:
        writer.append(PdfReader(io.BytesIO(handle.read())))
    writer.append(PdfReader(io.BytesIO(signature_pages(request))))
    writer.add_metadata({"/Title": request.document.title, "/Producer": "Moje nájemné"})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
