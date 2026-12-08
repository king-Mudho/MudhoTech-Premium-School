"""
Safe handling of branding images: the school logo and signatories' signatures.

Uploads are never stored as sent. Each one is opened with Pillow, checked
(PNG or JPEG only, size and pixel limits, a real decodable image), turned the
right way up, and re-encoded as a fresh PNG. Re-encoding drops metadata
(camera, GPS, comments) and anything that is not pixels, so an SVG, an HTML
file or a polyglot with a script inside never reaches a document.

Signatures are kept in the database, not at a public media URL: a signature
image is something to forge with, so only people allowed to manage signatories
or design certificates ever receive it, and only inside rendered artwork.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_SIDE_PX = 4000
MAX_PIXELS = 12_000_000
#: Smallest useful image. Smaller uploads are refused rather than printed blurry.
MIN_SIDE_PX = {"logo": 120, "signature": 120}
ALLOWED_FORMATS = {"PNG", "JPEG"}


class ImageRejected(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class CleanImage:
    png: bytes
    width: int
    height: int


def clean_image(upload, *, kind: str, transparent_white: bool = False) -> CleanImage:
    """Validate and re-encode an uploaded image. Raises ImageRejected."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    size = getattr(upload, "size", None)
    if size is None or size == 0:
        raise ImageRejected("empty_file", "The file is empty.")
    if size > MAX_UPLOAD_BYTES:
        raise ImageRejected("file_too_large", "Images are limited to 2 MB.")
    data = upload.read()
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
            width, height = probe.size
            probe.verify()  # structural check; the image must be reopened after this
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ImageRejected("not_an_image", "Upload a PNG or JPEG image.") from None
    if fmt not in ALLOWED_FORMATS:
        raise ImageRejected("unsupported_format", "Upload a PNG or JPEG image.")
    if width > MAX_SIDE_PX or height > MAX_SIDE_PX or width * height > MAX_PIXELS:
        raise ImageRejected("image_too_big", f"Images are limited to {MAX_SIDE_PX} pixels on each side.")
    minimum = MIN_SIDE_PX[kind]
    if max(width, height) < minimum:
        raise ImageRejected("image_too_small",
                            f"The image is only {width}×{height} pixels; use one at least {minimum} pixels wide.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)
            img = img.convert("RGBA")
    except Exception:
        raise ImageRejected("not_an_image", "Upload a PNG or JPEG image.") from None
    if transparent_white:
        img = _white_to_transparent(img)
        img = _trim(img)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)  # no metadata is copied across
    return CleanImage(png=out.getvalue(), width=img.width, height=img.height)


def _white_to_transparent(img, threshold: int = 235):
    """A signature scanned on white paper prints cleanly over any background."""
    from PIL import Image, ImageChops

    r, g, b, a = img.split()
    # 255 where every channel is at or above the threshold (paper), else 0 (ink).
    paper = ImageChops.multiply(
        ImageChops.multiply(r.point(lambda v: 255 if v >= threshold else 0),
                            g.point(lambda v: 255 if v >= threshold else 0)),
        b.point(lambda v: 255 if v >= threshold else 0),
    )
    alpha = Image.composite(Image.new("L", img.size, 0), a, paper)
    out = img.copy()
    out.putalpha(alpha)
    return out


def _trim(img):
    """Crop away transparent margins so the signature fills its box."""
    box = img.getchannel("A").getbbox()
    if box is None:
        raise ImageRejected("blank_image", "The image looks blank once its white background is removed.")
    return img.crop(box)


def png_data_uri(png: bytes) -> str:
    import base64

    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
