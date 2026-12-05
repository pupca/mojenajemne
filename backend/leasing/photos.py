"""Unit photo processing. Uploads are untrusted: decode with Pillow, re-encode as JPEG.

Re-encoding drops all metadata (EXIF GPS position, camera serial numbers) before a photo can
end up in a public listing, applies the EXIF rotation and caps the size.
"""

from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_SIDE = 2560
MAX_PHOTOS_PER_UNIT = 30
# Refuse decompression bombs well below Pillow's own warning threshold.
MAX_PIXELS = 60_000_000


class PhotoError(ValueError):
    pass


def process_photo(upload) -> tuple[ContentFile, int, int]:
    if upload.size > MAX_UPLOAD_BYTES:
        raise PhotoError("Fotka je větší než 15 MB.")
    try:
        with Image.open(upload) as probe:
            if probe.format not in {"JPEG", "PNG", "WEBP", "HEIF", "MPO"}:
                raise PhotoError("Nahrajte fotku ve formátu JPEG, PNG nebo WebP.")
            if probe.width * probe.height > MAX_PIXELS:
                raise PhotoError("Fotka má příliš velké rozlišení.")
            probe.verify()
        upload.seek(0)
        with Image.open(upload) as image:
            image = ImageOps.exif_transpose(image)
            image = image.convert("RGB")
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            out = BytesIO()
            image.save(out, "JPEG", quality=85, optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise PhotoError("Soubor není čitelná fotka.") from exc
    return ContentFile(out.getvalue(), name="photo.jpg"), image.width, image.height
