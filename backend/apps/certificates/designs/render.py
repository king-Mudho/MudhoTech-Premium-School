"""
Fill a pack design with real values and return finished SVG.

Rules, from the design standards (`DESIGN-STANDARDS.md` in the pack):

* Values are XML-escaped; nothing a user typed can become markup.
* The asset must be clean: no scripts, embedded objects, event handlers or
  external references. A file that fails the check is refused, not cleaned.
* Text is measured and shrunk to fit its box. Long names and long achievement
  wording are **never truncated**: if wording cannot fit even at the smallest
  readable size, rendering fails with a clear error instead of overlapping.
* Sample artwork keeps its "SAMPLE / NOT VALID" marking. Only an issued
  document (``sample=False``) replaces it, with the serial and a verification
  link.

Text measurement is an estimate from average DejaVu glyph widths. It is
deliberately conservative (it over-estimates), so text that "fits" here fits
on paper; the printed check in the print guide remains the final word.
"""

from __future__ import annotations

import base64
import io
import re
from dataclasses import dataclass, field
from html import escape

from . import CertificateDesign, IdCardDesign

# ----------------------------------------------------------------- safety


class DesignError(Exception):
    """A design asset is unusable, or the content cannot fit the design."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


_FORBIDDEN = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"<script",
        r"<foreignObject",
        r"<iframe",
        r"<object",
        r"<embed",
        r"<image",
        r"\son\w+\s*=",
        r"href\s*=",
        r"url\(\s*['\"]?\s*(?:https?:|//|data:)",
        r"@import",
        r"<!ENTITY",
        r"<!DOCTYPE",
    )
]


def load_asset(path) -> str:
    """Read an artwork file and refuse it if it contains anything active."""
    text = path.read_text(encoding="utf-8")
    for pattern in _FORBIDDEN:
        if pattern.search(text):
            raise DesignError(
                "unsafe_asset",
                f"Design file {path.name} contains disallowed content ({pattern.pattern}).",
            )
    if not text.lstrip().startswith("<svg"):
        raise DesignError("not_svg", f"Design file {path.name} is not an SVG document.")
    return text


#: The pack is set in DejaVu. Where it is not installed, fall back to faces with
#: similar (wide) metrics, so measured text still fits.
_FONT_STACKS = {
    "DejaVu Sans": "'DejaVu Sans', Verdana, 'Segoe UI', sans-serif",
    "DejaVu Serif": "'DejaVu Serif', Georgia, 'Times New Roman', serif",
}


def _with_font_fallbacks(svg: str) -> str:
    for face, stack in _FONT_STACKS.items():
        svg = svg.replace(f'font-family="{face}"', f'font-family="{stack}"')
    return svg


def esc(value) -> str:
    return escape(str(value or ""), quote=True)


# ----------------------------------------------------------------- measuring

_NARROW = set("ijlI.,;:'!|()[]{}`")
_WIDE = set("MWmw@%")


def text_width(text: str, font_size: float, *, bold: bool = False, letter_spacing: float = 0) -> float:
    """Estimated advance width of ``text`` in user units (conservative)."""
    total = 0.0
    for ch in text:
        if ch == " ":
            w = 0.33
        elif ch in _NARROW:
            w = 0.34
        elif ch in _WIDE:
            w = 0.92
        elif ch.isdigit():
            w = 0.64
        elif ch.isupper():
            w = 0.72
        elif ch.islower():
            w = 0.58
        else:  # punctuation, symbols, non-Latin scripts
            w = 0.75
        total += w
    width = total * font_size * (1.08 if bold else 1.0)
    return width + max(len(text) - 1, 0) * letter_spacing


def fit_font_size(text: str, *, base: float, minimum: float, max_width: float, bold: bool = False,
                  letter_spacing: float = 0) -> float | None:
    """Largest size ≤ base at which ``text`` fits; None if not even at ``minimum``."""
    width = text_width(text, base, bold=bold, letter_spacing=letter_spacing)
    if width <= max_width:
        return base
    size = base * max_width / width
    size = int(size * 2) / 2  # round down to half a unit
    if size < minimum:
        return None
    return size


def wrap(text: str, font_size: float, max_width: float) -> list[str]:
    """Greedy word wrap. A single word wider than the line stays whole."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and text_width(candidate, font_size) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


# ----------------------------------------------------------------- SVG text editing

_TEXT = re.compile(r"<text(?P<attrs>[^>]*)>(?P<content>[^<]*)</text>")


def _attr(attrs: str, name: str, default=None):
    m = re.search(rf'\s{name}="([^"]*)"', attrs)
    return m.group(1) if m else default


def _set_attr(attrs: str, name: str, value) -> str:
    if re.search(rf'\s{name}="[^"]*"', attrs):
        return re.sub(rf'(\s{name}=")[^"]*(")', rf"\g<1>{value}\g<2>", attrs)
    return f'{attrs} {name}="{value}"'


@dataclass
class _Doc:
    svg: str
    width: float
    height: float
    warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_asset(cls, path) -> "_Doc":
        svg = _with_font_fallbacks(load_asset(path))
        m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
        if not m:
            raise DesignError("no_viewbox", f"Design file {path.name} has no viewBox.")
        return cls(svg=svg, width=float(m.group(1)), height=float(m.group(2)))

    # -- finding

    def find(self, predicate):
        for m in _TEXT.finditer(self.svg):
            if predicate(m.group("content"), m.group("attrs")):
                return m
        return None

    def require(self, predicate, label):
        m = self.find(predicate)
        if m is None:
            raise DesignError("missing_slot", f"The design has no '{label}' text slot.")
        return m

    # -- editing

    def replace_match(self, m, new: str):
        self.svg = self.svg[: m.start()] + new + self.svg[m.end():]

    def max_width_for(self, attrs: str, margin: float) -> float:
        x = float(_attr(attrs, "x", 0))
        anchor = _attr(attrs, "text-anchor", "start")
        if anchor == "middle":
            return 2 * min(x - margin, self.width - margin - x)
        if anchor == "end":
            return x - margin
        return self.width - margin - x

    def fill(self, predicate, value: str, *, label: str, minimum: float, margin: float,
             required: bool = True, template: str | None = None, max_width: float | None = None):
        """
        Put ``value`` into the text slot found by ``predicate``, shrinking the
        font until it fits. ``template`` lets the slot keep surrounding wording
        (e.g. "Valid: {}").
        """
        m = self.find(predicate)
        if m is None:
            if required:
                raise DesignError("missing_slot", f"The design has no '{label}' text slot.")
            return
        attrs = m.group("attrs")
        text = (template.format(value) if template else value).strip()
        if not text:
            self.replace_match(m, "")
            return
        base = float(_attr(attrs, "font-size", 12))
        bold = _attr(attrs, "font-weight", "") in ("bold", "700", "800", "900")
        spacing = float(_attr(attrs, "letter-spacing", 0) or 0)
        limit = max_width if max_width is not None else self.max_width_for(attrs, margin)
        size = fit_font_size(text, base=base, minimum=minimum, max_width=limit, bold=bold,
                             letter_spacing=spacing)
        if size is None:
            raise DesignError(
                "text_too_long",
                f"The {label} is too long for this design, even at the smallest readable size.",
            )
        if size < base:
            self.warnings.append(f"{label}_shrunk")
            attrs = _set_attr(attrs, "font-size", f"{size:g}")
        self.replace_match(m, f"<text{attrs}>{esc(text)}</text>")

    def append(self, fragment: str):
        self.svg = self.svg.replace("</svg>", fragment + "</svg>", 1)


def _is(placeholder):
    return lambda content, attrs=None: content.strip() == "{{" + placeholder + "}}"


def _contains(fragment):
    return lambda content, attrs=None: fragment in content


def _sized(font_size):
    return lambda content, attrs: _attr(attrs, "font-size") == str(font_size) and bool(content.strip())


# ----------------------------------------------------------------- QR codes


def qr_group(data: str, *, x: float, y: float, size: float, border: int = 2,
             dark: str = "#111111") -> str:
    """A QR code as one vector path, with a white quiet zone, inside a square."""
    import segno

    qr = segno.make(data, error="m", micro=False)
    rows = list(qr.matrix_iter(border=border))
    modules = len(rows)
    unit = size / modules
    parts = []
    for r, row in enumerate(rows):
        c = 0
        while c < modules:
            if row[c]:
                start = c
                while c < modules and row[c]:
                    c += 1
                parts.append(f"M{start} {r}h{c - start}v1h-{c - start}z")
            else:
                c += 1
    path = "".join(parts)
    return (
        f'<g aria-label="Verification code">'
        f'<rect x="{x:g}" y="{y:g}" width="{size:g}" height="{size:g}" fill="#FFFFFF"/>'
        f'<path transform="translate({x:g} {y:g}) scale({unit:.5f})" fill="{dark}" '
        f'shape-rendering="crispEdges" d="{path}"/></g>'
    )


# ----------------------------------------------------------------- certificates

#: The wording block sits between the recipient's name and the award date.
_WORDING_TOP_LIMIT = 405
_WORDING_BOTTOM_LIMIT = 500
_WORDING_SIZES = (18, 17, 16, 15, 14, 13, 12)

#: Verification code position (x, y, size). Bottom-left is clear in all twelve
#: designs: right of the classic corner ornaments (which end at x=127), above
#: the modern bottom band (y>=750), left of the signature line (x>=215).
#: 78 units on a 1122-unit A4 width is about 20.6 mm.
_CERT_QR = (132, 630, 78)
#: The serial line is centred at x=561; at 620 units wide it spans 251-871,
#: clear of the code on the left and the modern corner band on the right.
_SERIAL_MAX_WIDTH = 620


@dataclass
class Rendered:
    svg: str
    warnings: list[str]


def render_certificate(
    design: CertificateDesign,
    *,
    school_name: str,
    school_motto: str,
    title: str,
    recipient_name: str,
    wording: str,
    award_date_label: str,
    serial: str = "",
    verify_url: str = "",
    sample: bool = True,
) -> Rendered:
    doc = _Doc.from_asset(design.path)
    margin = 90

    doc.fill(_is("school_name"), school_name, label="school name", minimum=11, margin=margin)
    doc.fill(_is("school_motto"), school_motto, label="school motto", minimum=8, margin=margin)
    # The title is the 34-unit heading in every certificate design.
    doc.fill(_sized(34), title.upper(), label="certificate title", minimum=20, margin=margin)
    doc.fill(_is("recipient_name"), recipient_name, label="recipient name", minimum=26, margin=margin)
    _fill_wording(doc, wording)
    doc.fill(_is("award_date"), award_date_label, label="award date", minimum=9, margin=margin)

    sample_line = doc.require(_contains("NOT VALID"), "sample marking")
    if sample:
        attrs = sample_line.group("attrs")
        doc.replace_match(sample_line, f"<text{attrs}>SAMPLE  •  NOT VALID  •  PREVIEW</text>")
    else:
        if not serial or not verify_url:
            raise DesignError("unissued", "An issued certificate needs a serial and a verification link.")
        doc.fill(_contains("NOT VALID"), f"SERIAL {serial}  •  VERIFY AT {verify_url}",
                 label="serial line", minimum=8, margin=margin, max_width=_SERIAL_MAX_WIDTH)
        doc.append(qr_group(verify_url, x=_CERT_QR[0], y=_CERT_QR[1], size=_CERT_QR[2]))
    return Rendered(svg=doc.svg, warnings=doc.warnings)


def _fill_wording(doc: _Doc, wording: str):
    first = doc.require(_is("achievement_line_1"), "achievement wording")
    attrs = first.group("attrs")
    second = doc.find(_is("achievement_line_2"))
    y1 = float(_attr(attrs, "y"))
    y2 = float(_attr(second.group("attrs"), "y")) if second else y1 + 28
    centre = (y1 + y2) / 2
    limit = doc.max_width_for(attrs, 90)
    text = " ".join((wording or "").split())

    chosen = None
    for size in _WORDING_SIZES:
        lines = wrap(text, size, limit) if text else []
        if any(text_width(line, size) > limit for line in lines):
            continue  # a single word is wider than the line
        lead = size * 1.5
        top = centre - (len(lines) - 1) * lead / 2
        bottom = centre + (len(lines) - 1) * lead / 2
        if top - size >= _WORDING_TOP_LIMIT and bottom <= _WORDING_BOTTOM_LIMIT:
            chosen = (size, lines, top, lead)
            break
    if chosen is None:
        raise DesignError(
            "text_too_long",
            "The achievement wording is too long for this design. Shorten it or choose a design with more room.",
        )
    size, lines, top, lead = chosen
    if size < _WORDING_SIZES[0]:
        doc.warnings.append("wording_shrunk")
    base_attrs = _set_attr(attrs, "font-size", f"{size:g}")
    block = "".join(
        f"<text{_set_attr(base_attrs, 'y', f'{top + i * lead:.1f}')}>{esc(line)}</text>"
        for i, line in enumerate(lines)
    )
    # Remove the second slot, then replace the first with the whole block.
    if second:
        doc.replace_match(second, "")
        first = doc.require(_is("achievement_line_1"), "achievement wording")
    doc.replace_match(first, block)


# ----------------------------------------------------------------- ID cards

_PHOTO_BOX = (32, 162, 205, 286)  # x, y, w, h in every front design
_QR_BOX = (675, 190, 135)  # x, y, size in every back design


def photo_data_uri(image_field) -> str | None:
    """
    Re-encode a stored photo as a small JPEG data URI cropped to the card's
    photo box. Re-encoding strips metadata and anything that is not pixels.
    Returns None when there is no usable photo.
    """
    if not image_field:
        return None
    try:
        from PIL import Image, ImageOps

        with image_field.open("rb") as fh:
            img = Image.open(fh)
            img = ImageOps.exif_transpose(img).convert("RGB")
        w, h = _PHOTO_BOX[2] * 2, _PHOTO_BOX[3] * 2  # ~2x for print sharpness
        img = ImageOps.fit(img, (w, h), method=Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
    except Exception:  # missing file, unreadable or not an image
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def render_id_card(
    design: IdCardDesign,
    *,
    side: str,
    school_name: str,
    school_contact: str,
    cardholder_name: str,
    role_detail: str,
    card_number: str,
    validity_label: str,
    photo: str | None = None,
    verify_url: str = "",
    sample: bool = True,
) -> Rendered:
    if side not in ("front", "back"):
        raise ValueError(side)
    doc = _Doc.from_asset(design.front_path if side == "front" else design.back_path)
    margin = 28
    official = "OFFICIAL STAFF CARD" if design.audience == "staff" else "OFFICIAL STUDENT CARD"

    doc.fill(_is("school_name"), school_name, label="school name", minimum=16, margin=margin)
    heading = doc.find(_contains("ID  /  "))
    if heading is not None and not sample:
        label = heading.group("content").split("/")[0].strip()
        doc.replace_match(heading, f"<text{heading.group('attrs')}>{esc(label)}</text>")

    footer = doc.require(_contains("SAMPLE"), "sample marking")
    if not sample:
        doc.replace_match(footer, f"<text{footer.group('attrs')}>{official}</text>")

    if side == "front":
        doc.fill(_is("cardholder_name"), cardholder_name, label="cardholder name", minimum=20,
                 margin=margin)
        doc.fill(_is("role_detail"), role_detail, label="role", minimum=14, margin=margin,
                 required=False)
        doc.fill(_contains("{{card_number}}"), card_number, label="card number", minimum=14,
                 margin=margin, template="ID  {}")
        doc.fill(_contains("{{validity_label}}"), validity_label, label="validity", minimum=12,
                 margin=margin, template="Valid: {}")
        if photo:
            x, y, w, h = _PHOTO_BOX
            # Drop the silhouette and its label, then lay the photo over the box.
            doc.svg = re.sub(r'<circle cx="134" cy="249"[^>]*/>', "", doc.svg)
            doc.svg = re.sub(r'<path d="M57 391[^"]*"[^>]*/>', "", doc.svg)
            label_m = doc.find(lambda c, a: c.strip() == "PHOTO")
            if label_m:
                doc.replace_match(label_m, "")
            doc.append(
                f'<defs><clipPath id="photo-clip"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12"/>'
                f'</clipPath></defs><image x="{x}" y="{y}" width="{w}" height="{h}" '
                f'preserveAspectRatio="xMidYMid slice" clip-path="url(#photo-clip)" href="{photo}"/>'
            )
        elif not sample:
            doc.warnings.append("no_photo")
    else:
        doc.fill(_contains("{{school_contact}}"), school_contact, label="school contact",
                 minimum=12, margin=margin, template="Contact: {}")
        doc.fill(_contains("{{card_number}}"), card_number, label="card number", minimum=12,
                 margin=margin, template="Card reference: {}")
        specimen = doc.find(_contains("specimen"))
        if specimen is not None and not sample:
            doc.replace_match(
                specimen,
                f"<text{specimen.group('attrs')}>This card does not by itself grant access.</text>",
            )
        if not sample:
            if not verify_url:
                raise DesignError("unissued", "An issued card needs a verification link.")
            x, y, size = _QR_BOX
            doc.svg = re.sub(
                r'<rect x="675" y="190" width="135" height="135"[^>]*/>', "", doc.svg, count=1
            )
            for word in ("QR", "PLACEHOLDER"):
                m = doc.find(lambda c, a, w=word: c.strip() == w)
                if m:
                    doc.replace_match(m, "")
            doc.append(qr_group(verify_url, x=x, y=y, size=size))
    return Rendered(svg=doc.svg, warnings=doc.warnings)
