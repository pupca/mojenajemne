"""Checks for uploaded lease documents. An upload is untrusted input.

Only a few formats are allowed and the file content must match its extension (magic bytes),
so a renamed executable or HTML page is refused. Files are always downloaded as attachments.
"""

from dataclasses import dataclass
from pathlib import PurePath

from django.core.files.uploadedfile import UploadedFile

MAX_SIZE = 20 * 1024 * 1024


@dataclass(frozen=True)
class Format:
    content_type: str
    magic: tuple[bytes, ...]


FORMATS = {
    "pdf": Format("application/pdf", (b"%PDF-",)),
    "docx": Format(
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        (b"PK\x03\x04",),
    ),
    "jpg": Format("image/jpeg", (b"\xff\xd8\xff",)),
    "jpeg": Format("image/jpeg", (b"\xff\xd8\xff",)),
    "png": Format("image/png", (b"\x89PNG\r\n\x1a\n",)),
}


class DocumentError(Exception):
    pass


def check_upload(upload: UploadedFile) -> tuple[str, str]:
    """Returns (extension, content type) or raises DocumentError with a Czech message."""
    extension = PurePath(upload.name or "").suffix.lower().lstrip(".")
    fmt = FORMATS.get(extension)
    if fmt is None:
        raise DocumentError("Nahrajte PDF, DOCX, JPG nebo PNG.")
    if upload.size > MAX_SIZE:
        raise DocumentError("Soubor může mít nejvýš 20 MB.")
    if upload.size == 0:
        raise DocumentError("Soubor je prázdný.")
    upload.seek(0)
    head = upload.read(16)
    upload.seek(0)
    if not any(head.startswith(m) for m in fmt.magic):
        raise DocumentError("Obsah souboru neodpovídá jeho příponě.")
    return ("jpg" if extension == "jpeg" else extension), fmt.content_type


def title_from_name(name: str) -> str:
    """'01 - NÁJEMNÍ SMLOUVA.pdf' → '01 - NÁJEMNÍ SMLOUVA'."""
    return PurePath(name).stem.strip()[:200] or "Dokument"
