"""
Draw a validated layout as SVG in millimetres.

The same function draws the editor preview, the catalogue thumbnail and the
issued certificate, so they cannot disagree. It reports two kinds of finding:

* **problems** (``severity="error"``): text that cannot fit its box even at its
  smallest size, essential elements outside the safe area (10 mm on
  certificates, 3 mm on ID cards). A template
  cannot use a layout version with problems in its sample, and issuing refuses
  a certificate whose real values cause one.
* **warnings**: text shrunk to fit, elements overlapping, a missing or
  low-resolution logo. Shown in the editor; they do not block anything.

Text is measured with the conservative estimate in `designs.render`, wrapped
on spaces, and broken inside a word only when one word is wider than the box
(names and scripts without spaces must still fit, never be cut off).
"""

from __future__ import annotations

import base64
import io
import re
from dataclasses import dataclass, field
from html import escape

from apps.certificates.designs.render import qr_group, text_width
from apps.certificates.layouts import PAGES, TOKEN

PT_TO_MM = 25.4 / 72
FONT_STACKS = {
    "serif": "'DejaVu Serif', Georgia, 'Times New Roman', serif",
    "sans": "'DejaVu Sans', Verdana, 'Segoe UI', sans-serif",
}
#: Below this the logo prints visibly soft. Design standards: "low-resolution
#: images trigger a warning".
MIN_LOGO_DPI = 150


@dataclass
class Finding:
    code: str
    message: str
    element: str | None = None
    severity: str = "warning"

    def as_dict(self):
        return {"code": self.code, "message": self.message, "element": self.element,
                "severity": self.severity}


@dataclass
class Drawn:
    svg: str
    findings: list[Finding] = field(default_factory=list)
    #: Per text element, the font size actually used (for the editor).
    fitted: dict[str, float] = field(default_factory=dict)

    @property
    def problems(self):
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self):
        return [f for f in self.findings if f.severity == "warning"]


def _esc(value) -> str:
    return escape(str(value), quote=True)


def _fmt(n: float) -> str:
    return f"{n:.2f}".rstrip("0").rstrip(".")


# ----------------------------------------------------------------- text fitting


def _break_word(word: str, size: float, limit: float, spacing: float, bold: bool) -> list[str]:
    """Split one over-long word into pieces that each fit."""
    pieces, current = [], ""
    for ch in word:
        if current and _width(current + ch, size, spacing, bold) > limit:
            pieces.append(current)
            current = ch
        else:
            current += ch
    if current:
        pieces.append(current)
    return pieces


def _width(text: str, size: float, spacing: float, bold: bool) -> float:
    return text_width(text, size, bold=bold, letter_spacing=spacing)


def wrap_lines(text: str, size: float, limit: float, *, spacing: float = 0, bold: bool = False) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for word in paragraph.split():
            pieces = [word]
            if _width(word, size, spacing, bold) > limit:
                pieces = _break_word(word, size, limit, spacing, bold)
            for piece in pieces:
                candidate = f"{current} {piece}".strip()
                if current and _width(candidate, size, spacing, bold) > limit:
                    lines.append(current)
                    current = piece
                else:
                    current = candidate
        lines.append(current)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def fit_text(text: str, el: dict) -> tuple[float, list[str]] | None:
    """Largest size (pt) between the element's size and minimum at which the text fits."""
    size_pt = el["size_pt"]
    while size_pt >= el["min_size_pt"] - 1e-9:
        size = size_pt * PT_TO_MM
        spacing = el["letter_spacing_pt"] * PT_TO_MM
        lines = wrap_lines(text, size, el["w"], spacing=spacing, bold=el["bold"])
        height = len(lines) * size * el["line_height"]
        if height <= el["h"] + 0.01 and all(
            _width(line, size, spacing, el["bold"]) <= el["w"] + 0.01 for line in lines
        ):
            return size_pt, lines
        size_pt = round(size_pt - 0.5, 2)
    return None


# ----------------------------------------------------------------- backgrounds

_TEXT_ELEMENT = re.compile(r"<text\b[^>]*>.*?</text>", re.DOTALL)


def _pack_background(key: str, page, side: str = "front") -> str:
    """The pack design's ornaments and borders, with all of its text removed."""
    from apps.certificates.designs import CERTIFICATE_DESIGNS, ID_CARD_DESIGNS
    from apps.certificates.designs.render import _with_font_fallbacks, load_asset

    if page.kind == "id_card":
        design = ID_CARD_DESIGNS[key]
        path = design.front_path if side == "front" else design.back_path
    else:
        path = CERTIFICATE_DESIGNS[key].path
    svg = _with_font_fallbacks(load_asset(path))
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    vw, vh = float(m.group(1)), float(m.group(2))
    inner = svg[svg.index(">", svg.index("<svg")) + 1: svg.rindex("</svg>")]
    inner = _TEXT_ELEMENT.sub("", inner)
    # Ids inside the pack file (gradients, patterns) are kept: one background per page.
    return (f'<svg x="0" y="0" width="{_fmt(page.width_mm)}" height="{_fmt(page.height_mm)}" '
            f'viewBox="0 0 {_fmt(vw)} {_fmt(vh)}" preserveAspectRatio="none">{inner}</svg>')


def _frame_background(page, primary: str, accent: str) -> str:
    """A double-rule frame in the layout's colours; works in either orientation."""
    w, h = page.width_mm, page.height_mm
    if page.kind == "id_card":
        # A card: a coloured band along the top edge and a thin accent rule.
        band = 2.2
        return (
            f'<rect x="0" y="0" width="{_fmt(w)}" height="{_fmt(h)}" fill="#ffffff"/>'
            f'<rect x="0" y="0" width="{_fmt(w)}" height="{band}" fill="{primary}"/>'
            f'<rect x="0" y="{band}" width="{_fmt(w)}" height="0.5" fill="{accent}"/>'
            f'<rect x="0" y="{_fmt(h - 1.6)}" width="{_fmt(w)}" height="1.6" fill="{primary}"/>'
        )
    return (
        f'<rect x="0" y="0" width="{_fmt(w)}" height="{_fmt(h)}" fill="#fffdf8"/>'
        f'<rect x="5" y="5" width="{_fmt(w - 10)}" height="{_fmt(h - 10)}" fill="none" '
        f'stroke="{primary}" stroke-width="1.6"/>'
        f'<rect x="7.5" y="7.5" width="{_fmt(w - 15)}" height="{_fmt(h - 15)}" fill="none" '
        f'stroke="{accent}" stroke-width="0.5"/>'
    )


# ----------------------------------------------------------------- logo


def logo_image(image_field, box_w_mm: float, box_h_mm: float):
    """
    Re-encode the school logo as PNG (dropping metadata and anything that is not
    pixels). Returns (data_uri, effective_dpi) or (None, None) if unusable.
    """
    if not image_field:
        return None, None
    try:
        from PIL import Image, ImageOps

        with image_field.open("rb") as fh:
            img = Image.open(fh)
            img = ImageOps.exif_transpose(img)
            img.load()
        img = img.convert("RGBA")
        src_w, src_h = img.size
        # The logo keeps its aspect ratio inside the box ("meet").
        scale = min(box_w_mm / src_w, box_h_mm / src_h)
        printed_w_in = src_w * scale / 25.4
        dpi = src_w / printed_w_in if printed_w_in else 0
        cap = 300 / 25.4  # pixels per mm at 300 dpi; no need for more
        max_px = (int(box_w_mm * cap), int(box_h_mm * cap))
        if src_w > max_px[0] or src_h > max_px[1]:
            img.thumbnail(max_px, Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
    except Exception:  # missing file, unreadable or not an image
        return None, None
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"), dpi


def photo_image(image_field, box_w_mm: float, box_h_mm: float) -> str | None:
    """
    The cardholder's photo, cropped to the box's shape and re-encoded as JPEG
    (metadata and anything that is not pixels dropped). None if unusable.
    """
    if not image_field:
        return None
    try:
        from PIL import Image, ImageOps

        with image_field.open("rb") as fh:
            img = Image.open(fh)
            img = ImageOps.exif_transpose(img).convert("RGB")
        px_per_mm = 300 / 25.4
        size = (max(int(box_w_mm * px_per_mm), 1), max(int(box_h_mm * px_per_mm), 1))
        img = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85, optimize=True)
    except Exception:  # missing file, unreadable or not an image
        return None
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _photo_placeholder(x, y, w, h) -> str:
    """A neutral head-and-shoulders silhouette, for previews and cards without a photo."""
    cx, r = x + w / 2, min(w, h) * 0.2
    return (
        f'<g><rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(w)}" height="{_fmt(h)}" rx="1" fill="#e8edf1"/>'
        f'<circle cx="{_fmt(cx)}" cy="{_fmt(y + h * 0.38)}" r="{_fmt(r)}" fill="#c3ccd5"/>'
        f'<path d="M{_fmt(x + w * 0.18)} {_fmt(y + h)} Q{_fmt(cx)} {_fmt(y + h * 0.52)} '
        f'{_fmt(x + w * 0.82)} {_fmt(y + h)} Z" fill="#c3ccd5"/></g>'
    )


# ----------------------------------------------------------------- drawing


def _overlaps(a, b) -> bool:
    ix = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    iy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return ix > 0.5 and iy > 0.5


def _substitute(text: str, values: dict) -> str:
    return TOKEN.sub(lambda m: str(values.get(m.group(1), "") or ""), text)


#: How each field is named in a warning.
FIELD_NAMES = {
    "recipient_name": "the recipient's name", "title": "the title", "wording": "the wording",
    "award_date": "the award date", "serial": "the serial number",
    "cardholder_name": "the cardholder's name", "role_detail": "the class or job title",
    "id_number": "the ID number", "card_number": "the card number", "valid_until": "the expiry date",
    "issued_on": "the issue date", "card_title": "the card title",
    "school_name": "the school name", "school_motto": "the school motto",
    "school_contact": "the school phone, email and website",
}


def _field_name(key: str) -> str:
    return FIELD_NAMES.get(key, key.replace("_", " "))


#: School-profile fields: an empty one is fixed in school settings, not on the layout.
SCHOOL_FIELDS = {"school_name", "school_motto", "school_contact"}


def _empty_fields(el: dict, values: dict, text: str, out: Drawn):
    """Warn when a field this text uses has no value, so nobody is surprised by a blank."""
    empty = [k for k in dict.fromkeys(TOKEN.findall(el["text"])) if not str(values.get(k) or "").strip()]
    if not empty:
        return
    names = " and ".join(_field_name(k) for k in empty)
    plural = len(empty) > 1 or empty == ["school_contact"]  # "phone, email and website" is several
    verb = "are" if plural else "is"
    where = f" Fill {'them' if plural else 'it'} in under school settings." if set(empty) <= SCHOOL_FIELDS else ""
    shown = f"prints as “{text}”" if text else "prints nothing"
    out.findings.append(Finding("empty_field", f"{el['name'] or el['id']}: {names} {verb} empty, so it {shown}.{where}",
                                el["id"]))


def draw(layout: dict, *, values: dict, sample: bool, logo=None, verify_url: str = "",
         show_placeholders: bool = True, signatures: dict | None = None, side: str = "front",
         photo=None) -> Drawn:
    """
    ``layout`` is the output of `validate_layout`. ``values`` maps field names
    to strings. ``logo`` is the school logo image field (or None).
    ``signatures`` maps signatory ids to (png bytes, width px, height px) for
    the signatories who may sign now; any other id is a problem. ``side``
    picks the front or back of an ID card; ``photo`` is the cardholder's
    photo image field, possibly empty, or None when there is no cardholder.
    """
    signatures = signatures or {}
    page = PAGES[layout["page"]]
    w, h = page.width_mm, page.height_mm
    out = Drawn(svg="")
    parts: list[str] = []
    back = side == "back"
    elements = layout.get("back_elements", []) if back else layout["elements"]

    bg = (layout.get("back_background") or "none") if back else layout["background"]
    if bg.startswith("design:"):
        parts.append(_pack_background(bg.split(":", 1)[1], page, side))
    elif bg == "frame":
        parts.append(_frame_background(page, layout["primary"], layout["accent"]))
    else:
        parts.append(f'<rect x="0" y="0" width="{_fmt(w)}" height="{_fmt(h)}" fill="#ffffff"/>')

    m = page.safe_margin_mm
    for el in elements:
        eid = el["id"]
        x, y, ew, eh = el["x"], el["y"], el["w"], el["h"]
        if el["essential"] and (x < m - 0.01 or y < m - 0.01 or x + ew > w - m + 0.01
                                or y + eh > h - m + 0.01):
            out.findings.append(Finding("outside_safe_area",
                                        f"{el['name'] or eid} is outside the {m:g} mm safe area.", eid, "error"))
        kind = el["type"]
        if kind == "rect":
            parts.append(
                f'<rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(ew)}" height="{_fmt(eh)}" '
                f'rx="{_fmt(el["radius_mm"])}" fill="{el["fill"]}" stroke="{el["stroke"]}" '
                f'stroke-width="{_fmt(el["stroke_mm"])}"/>'
            )
        elif kind == "line":
            if ew >= eh:
                x1, y1, x2, y2 = x, y + eh / 2, x + ew, y + eh / 2
            else:
                x1, y1, x2, y2 = x + ew / 2, y, x + ew / 2, y + eh
            parts.append(
                f'<line x1="{_fmt(x1)}" y1="{_fmt(y1)}" x2="{_fmt(x2)}" y2="{_fmt(y2)}" '
                f'stroke="{el["color"]}" stroke-width="{_fmt(el["stroke_mm"])}"/>'
            )
        elif kind == "image" and el["source"] == "signature":
            found = signatures.get(el["signatory"])
            if found is None:
                out.findings.append(Finding(
                    "signatory_unavailable",
                    f"{el['name'] or eid}: that signatory is not active, so their signature cannot be used.",
                    eid, "error"))
                if show_placeholders:
                    parts.append(_placeholder(x, y, ew, eh, "SIGNATURE"))
            else:
                png, width_px, height_px = found
                from apps.certificates.branding import png_data_uri

                parts.append(
                    f'<image x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(ew)}" height="{_fmt(eh)}" '
                    f'preserveAspectRatio="xMidYMax meet" href="{png_data_uri(png)}"/>'
                )
                scale = min(ew / width_px, eh / height_px)
                dpi = width_px / (width_px * scale / 25.4)
                if dpi < MIN_LOGO_DPI:
                    out.findings.append(Finding(
                        "low_resolution_signature",
                        f"{el['name'] or eid}: the signature prints at about {int(dpi)} dpi at this size; "
                        f"upload a larger scan (at least {MIN_LOGO_DPI} dpi).", eid))
        elif kind == "image" and el["source"] == "photo":
            # ``photo`` is None only when there is no cardholder (the editor's
            # sample); a cardholder without a photo passes an empty field.
            uri = photo_image(photo, ew, eh) if photo is not None else None
            if uri:
                parts.append(
                    f'<defs><clipPath id="clip-{_esc(eid)}"><rect x="{_fmt(x)}" y="{_fmt(y)}" '
                    f'width="{_fmt(ew)}" height="{_fmt(eh)}" rx="1"/></clipPath></defs>'
                    f'<image x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(ew)}" height="{_fmt(eh)}" '
                    f'preserveAspectRatio="xMidYMid slice" clip-path="url(#clip-{_esc(eid)})" href="{uri}"/>'
                )
            else:
                if photo is not None or not sample:
                    out.findings.append(Finding(
                        "no_photo", "This cardholder has no usable photo; an outline prints where it goes.", eid))
                parts.append(_photo_placeholder(x, y, ew, eh))
        elif kind == "image":
            uri, dpi = logo_image(logo, ew, eh) if logo else (None, None)
            if uri:
                parts.append(
                    f'<image x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(ew)}" height="{_fmt(eh)}" '
                    f'preserveAspectRatio="xMidYMid meet" href="{uri}"/>'
                )
                if dpi < MIN_LOGO_DPI:
                    out.findings.append(Finding(
                        "low_resolution_logo",
                        f"The school logo prints at about {int(dpi)} dpi at this size; "
                        f"use a larger image or a smaller box (at least {MIN_LOGO_DPI} dpi).", eid))
            else:
                out.findings.append(Finding("logo_missing",
                                            "No school logo is set in school settings; nothing prints here.",
                                            eid))
                if show_placeholders:
                    parts.append(_placeholder(x, y, ew, eh, "LOGO"))
        elif kind == "qr":
            if sample or not verify_url:
                parts.append(_placeholder(x, y, ew, eh, "QR"))
            else:
                parts.append(qr_group(verify_url, x=x, y=y, size=ew, dark=el["color"]))
        else:
            parts.append(_text(el, values, out))

    texts = [e for e in elements if e["type"] in ("text", "image", "qr")]
    for i, a in enumerate(texts):
        for b in texts[i + 1:]:
            if _overlaps(a, b):
                out.findings.append(Finding(
                    "overlap", f"{a['name'] or a['id']} overlaps {b['name'] or b['id']}.", a["id"]))

    if sample:
        parts.append(_sample_marking(w, h))
    out.svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_fmt(w)}mm" height="{_fmt(h)}mm" '
        f'viewBox="0 0 {_fmt(w)} {_fmt(h)}">' + "".join(parts) + "</svg>"
    )
    return out


def _placeholder(x, y, w, h, label):
    size = max(min(w, h) * 0.22, 2)
    return (
        f'<g><rect x="{_fmt(x)}" y="{_fmt(y)}" width="{_fmt(w)}" height="{_fmt(h)}" fill="#f3f4f6" '
        f'stroke="#9ca3af" stroke-width="0.3" stroke-dasharray="1.2 0.8"/>'
        f'<text x="{_fmt(x + w / 2)}" y="{_fmt(y + h / 2 + size * 0.35)}" text-anchor="middle" '
        f'font-family="{FONT_STACKS["sans"]}" font-size="{_fmt(size)}" fill="#6b7280">{label}</text></g>'
    )


def _text(el: dict, values: dict, out: Drawn) -> str:
    raw = _substitute(el["text"], values)
    text = "\n".join(" ".join(line.split()) for line in raw.split("\n")).strip()
    if el["uppercase"]:
        text = text.upper()
    _empty_fields(el, values, text, out)
    if not text:
        return ""
    fitted = fit_text(text, el)
    eid = el["id"]
    if fitted is None:
        out.findings.append(Finding(
            "text_overflow",
            f"{el['name'] or eid}: the text does not fit even at {el['min_size_pt']:g} pt. "
            "Make the box bigger or shorten the text.", eid, "error"))
        # Draw it at the minimum size anyway so the editor shows the overflow.
        size_pt = el["min_size_pt"]
        lines = wrap_lines(text, size_pt * PT_TO_MM, el["w"], spacing=el["letter_spacing_pt"] * PT_TO_MM,
                           bold=el["bold"])
    else:
        size_pt, lines = fitted
        if size_pt < el["size_pt"]:
            out.findings.append(Finding("text_shrunk",
                                        f"{el['name'] or eid} shrunk to {size_pt:g} pt to fit.", eid))
    out.fitted[eid] = size_pt
    size = size_pt * PT_TO_MM
    lead = size * el["line_height"]
    block = len(lines) * lead
    if el["valign"] == "top":
        top = el["y"]
    elif el["valign"] == "bottom":
        top = el["y"] + el["h"] - block
    else:
        top = el["y"] + (el["h"] - block) / 2
    anchor, x = {"left": ("start", el["x"]), "center": ("middle", el["x"] + el["w"] / 2),
                 "right": ("end", el["x"] + el["w"])}[el["align"]]
    attrs = (
        f'font-family="{FONT_STACKS[el["font"]]}" font-size="{_fmt(size)}" fill="{el["color"]}" '
        f'text-anchor="{anchor}"'
        + (' font-weight="bold"' if el["bold"] else "")
        + (' font-style="italic"' if el["italic"] else "")
        + (f' letter-spacing="{_fmt(el["letter_spacing_pt"] * PT_TO_MM)}"' if el["letter_spacing_pt"] else "")
    )
    # Baseline about 0.8 of the line's font size below the line's top.
    rows = "".join(
        f'<text x="{_fmt(x)}" y="{_fmt(top + i * lead + (lead - size) / 2 + size * 0.8)}" {attrs}>'
        f"{_esc(line)}</text>"
        for i, line in enumerate(lines)
    )
    return f'<g data-element="{_esc(eid)}">{rows}</g>'


def _sample_marking(w, h) -> str:
    """Sample output stays marked SAMPLE / NOT VALID (design standards)."""
    size = min(w, h) * 0.11
    return (
        f'<g opacity="0.14" pointer-events="none"><text x="{_fmt(w / 2)}" y="{_fmt(h / 2)}" '
        f'transform="rotate(-24 {_fmt(w / 2)} {_fmt(h / 2)})" text-anchor="middle" '
        f'dominant-baseline="middle" font-family="{FONT_STACKS["sans"]}" font-weight="bold" '
        f'font-size="{_fmt(size)}" fill="#b91c1c">SAMPLE · NOT VALID</text></g>'
    )
