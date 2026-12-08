"""
Editable certificate and ID-card layouts: bounded, structured element definitions.

The template editor never stores markup. A layout is a page size, a background
choice and a list of elements (text, logo, verification code, line, box), each
with a position and size in **millimetres**. `render.py` turns that into SVG
with a millimetre viewBox, so the editor preview, the issued artwork and the
printed page all use the same coordinates (design standards: "use physical
units for print layouts", "one canonical layout engine for preview and export").

`validate_layout` is the only way data gets in. It rejects unknown element
types, unknown fields, unknown placeholders, out-of-range numbers, colours
that are not plain hex, and anything off the page. It returns cleaned data.

A certificate layout has one side. An ID-card layout (CR80, 85.6 × 53.98 mm,
landscape or portrait) has a front and a back; both sides share the page size,
and element ids are unique across the card. Card layouts draw from their own
field list (`CARD_FIELDS`), which has no home address, birth date, medical or
guardian details at all (BR-CRT-024).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Bump when the drawing of layouts changes, so issued documents record which
#: revision of the engine drew them.
ENGINE_REVISION = "layout-2026.1"


#: Design standards: "Safe text area: at least 10 mm inside trim".
SAFE_MARGIN_MM = 10
#: Design standards: "test actual printed QR scanning". 18 mm scans reliably
#: from a phone at reading distance; smaller codes are refused.
MIN_QR_MM = 18

#: A card is 53.98 mm tall, so the certificate's 10 mm margin cannot apply.
#: 3 mm is the starting point the standards give for bleed and is used here as
#: the card's safe margin; 12 mm codes are a little smaller than the pack's own
#: (13.5 mm). Both are assumptions to confirm on the school's printer (B-12).
CARD_SAFE_MARGIN_MM = 3
CARD_MIN_QR_MM = 12


@dataclass(frozen=True)
class PageSize:
    key: str
    label: str
    width_mm: float
    height_mm: float
    kind: str = "certificate"  # or "id_card"
    safe_margin_mm: float = SAFE_MARGIN_MM
    min_qr_mm: float = MIN_QR_MM


PAGES = {
    p.key: p
    for p in (
        PageSize("a4-landscape", "A4 landscape", 297, 210),
        PageSize("a4-portrait", "A4 portrait", 210, 297),
        PageSize("card-landscape", "ID card, landscape (CR80)", 85.6, 53.98, "id_card",
                 CARD_SAFE_MARGIN_MM, CARD_MIN_QR_MM),
        PageSize("card-portrait", "ID card, portrait (CR80)", 53.98, 85.6, "id_card",
                 CARD_SAFE_MARGIN_MM, CARD_MIN_QR_MM),
    )
}

KINDS = ("certificate", "id_card")

#: The values a text element may print, with a description for the editor.
#: Each maps to a value the issuing service supplies; nothing else can be
#: substituted, so a layout cannot pull other learner details onto a page.
FIELDS = {
    "recipient_name": "The recipient's full name",
    "title": "The certificate title (the template's title, or its name)",
    "wording": "The achievement wording from the template",
    "school_name": "School name, from the school profile",
    "school_motto": "School motto, from the school profile",
    "award_date": "Award date, e.g. 3 December 2026",
    "serial": "The certificate's serial number (blank in previews)",
}

#: Sample values used by previews. Fictional, and the preview is marked SAMPLE.
SAMPLE_VALUES = {
    "recipient_name": "Sample Recipient",
    "title": "Certificate of Achievement",
    "wording": "in recognition of commendable effort and achievement during the year.",
    "award_date": "1 January 2026",
    "serial": "SAMPLE",
}

#: Stress values for the "long names" preview: long, multilingual, no spaces.
STRESS_VALUES = {
    "recipient_name": "Nokuthula Tendai Chiedza Mupfumira-Hlongwane Ndlovu",
    "title": "Certificate of Outstanding Achievement and Service",
    "wording": (
        "in recognition of sustained excellence in mathematics, science and leadership, "
        "and generous service to fellow learners — Ũtheri wa ũrutani, ఉత్తమ ప్రతిభ, 優秀賞."
    ),
    "award_date": "30 September 2026",
    "serial": "CERT000123456",
}

#: BR-CRT-024. What an ID card may print. There is deliberately no address,
#: birth date, phone, blood group, medical or guardian field: a card layout
#: cannot put them on a card however it is edited.
CARD_FIELDS = {
    "cardholder_name": "The cardholder's full name",
    "role_detail": "Class (learners) or job title (staff)",
    "id_number": "Admission number (learners) or employee ID (staff)",
    "card_number": "The card's serial number (blank in previews)",
    "valid_until": "Expiry date, or \"No expiry\"",
    "issued_on": "Issue date",
    "card_title": "The card title from the ID-card design",
    "school_name": "School name, from the school profile",
    "school_motto": "School motto, from the school profile",
    "school_contact": "School phone, email or website, from the school profile",
}

CARD_SAMPLE_VALUES = {
    "cardholder_name": "Sample Cardholder",
    "role_detail": "Form 2 A",
    "id_number": "ADM00000",
    "card_number": "SAMPLE",
    "valid_until": "31 December 2026",
    "issued_on": "1 January 2026",
    "card_title": "Student Identity Card",
}

CARD_STRESS_VALUES = {
    "cardholder_name": "Nokuthula Tendai Chiedza Mupfumira-Hlongwane",
    "role_detail": "Senior Mathematics and Science Teacher, Head of Department",
    "id_number": "EMP-2026-000123",
    "card_number": "IDC000123456",
    "valid_until": "30 September 2026",
    "issued_on": "30 September 2025",
    "card_title": "Ũtheri Staff Identity Card · 職員証",
}


def fields_for(kind: str) -> dict:
    return CARD_FIELDS if kind == "id_card" else FIELDS


TOKEN = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
ELEMENT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")

ELEMENT_TYPES = ("text", "image", "qr", "line", "rect")
BACKGROUNDS = ("none", "frame", "design")
MAX_ELEMENTS = 60
MAX_TEXT = 600
IMAGE_SOURCES = {"certificate": ("school_logo", "signature"),
                 "id_card": ("school_logo", "signature", "photo")}


class LayoutError(Exception):
    """Layout data that cannot be accepted."""

    def __init__(self, code: str, message: str, *, element: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.element = element


def _number(raw, *, name, lo, hi, element):
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise LayoutError("invalid_number", f"{name} must be a number.", element=element)
    value = float(raw)
    if value != value or value < lo or value > hi:  # NaN or out of range
        raise LayoutError("out_of_range", f"{name} must be between {lo:g} and {hi:g}.", element=element)
    return round(value, 2)


def _colour(raw, *, name, element, allow_none=False):
    if allow_none and raw in (None, "", "none"):
        return "none"
    if not isinstance(raw, str) or not HEX.match(raw):
        raise LayoutError("invalid_colour", f"{name} must be a colour like #1a2b3c.", element=element)
    return raw.lower()


def _choice(raw, options, *, name, element):
    if raw not in options:
        raise LayoutError("invalid_choice", f"{name} must be one of: {', '.join(options)}.", element=element)
    return raw


def _bool(raw, *, name, element):
    if not isinstance(raw, bool):
        raise LayoutError("invalid_boolean", f"{name} must be true or false.", element=element)
    return raw


_COMMON = {"id", "type", "name", "x", "y", "w", "h", "locked", "essential"}
_ALLOWED = {
    "text": _COMMON | {"text", "font", "size_pt", "min_size_pt", "bold", "italic", "align",
                       "valign", "color", "uppercase", "letter_spacing_pt", "line_height"},
    "image": _COMMON | {"source", "signatory"},
    "qr": _COMMON | {"color"},
    "line": _COMMON | {"color", "stroke_mm"},
    "rect": _COMMON | {"fill", "stroke", "stroke_mm", "radius_mm"},
}

_DEFAULTS = {
    "text": {"font": "serif", "size_pt": 14, "min_size_pt": 9, "bold": False, "italic": False,
             "align": "center", "valign": "middle", "color": "#1f2937", "uppercase": False,
             "letter_spacing_pt": 0, "line_height": 1.25, "essential": True},
    "image": {"source": "school_logo", "essential": False},
    "qr": {"color": "#111111", "essential": True},
    "line": {"color": "#9ca3af", "stroke_mm": 0.4, "essential": False},
    "rect": {"fill": "none", "stroke": "#9ca3af", "stroke_mm": 0.4, "radius_mm": 0, "essential": False},
}


def _element(raw, page: PageSize) -> dict:
    fields = fields_for(page.kind)
    if not isinstance(raw, dict):
        raise LayoutError("invalid_element", "Each element must be an object.")
    eid = raw.get("id")
    if not isinstance(eid, str) or not ELEMENT_ID.match(eid):
        raise LayoutError("invalid_id", "Element ids use lowercase letters, digits and hyphens (up to 40).")
    kind = _choice(raw.get("type"), ELEMENT_TYPES, name="type", element=eid)
    unknown = set(raw) - _ALLOWED[kind]
    if unknown:
        raise LayoutError("unknown_property", f"Unknown {kind} properties: {', '.join(sorted(unknown))}.",
                          element=eid)
    data = {**_DEFAULTS[kind], **raw}
    name = data.get("name", "")
    if not isinstance(name, str) or len(name) > 60:
        raise LayoutError("invalid_name", "Element names are text of up to 60 characters.", element=eid)

    out = {"id": eid, "type": kind, "name": name.strip()}
    out["x"] = _number(data.get("x"), name="x", lo=0, hi=page.width_mm, element=eid)
    out["y"] = _number(data.get("y"), name="y", lo=0, hi=page.height_mm, element=eid)
    out["w"] = _number(data.get("w"), name="Width", lo=1, hi=page.width_mm, element=eid)
    out["h"] = _number(data.get("h"), name="Height", lo=0.2 if kind == "line" else 1, hi=page.height_mm,
                       element=eid)
    if out["x"] + out["w"] > page.width_mm + 0.01 or out["y"] + out["h"] > page.height_mm + 0.01:
        raise LayoutError("off_page", "The element runs off the page.", element=eid)
    out["locked"] = _bool(data.get("locked", False), name="locked", element=eid)
    out["essential"] = _bool(data["essential"], name="essential", element=eid)

    if kind == "text":
        text = data.get("text", "")
        if not isinstance(text, str) or not text.strip():
            raise LayoutError("empty_text", "A text element needs some text or a field.", element=eid)
        if len(text) > MAX_TEXT:
            raise LayoutError("text_too_long", f"Text is limited to {MAX_TEXT} characters.", element=eid)
        bad = sorted({m.group(1) for m in TOKEN.finditer(text)} - set(fields))
        if bad:
            raise LayoutError("unknown_field", f"Unknown fields: {', '.join(bad)}.", element=eid)
        out["text"] = text.replace("\r\n", "\n")
        out["font"] = _choice(data["font"], ("serif", "sans"), name="font", element=eid)
        out["size_pt"] = _number(data["size_pt"], name="Font size", lo=6, hi=96, element=eid)
        out["min_size_pt"] = _number(data["min_size_pt"], name="Smallest font size", lo=6,
                                     hi=out["size_pt"], element=eid)
        out["bold"] = _bool(data["bold"], name="bold", element=eid)
        out["italic"] = _bool(data["italic"], name="italic", element=eid)
        out["align"] = _choice(data["align"], ("left", "center", "right"), name="align", element=eid)
        out["valign"] = _choice(data["valign"], ("top", "middle", "bottom"), name="valign", element=eid)
        out["color"] = _colour(data["color"], name="Text colour", element=eid)
        out["uppercase"] = _bool(data["uppercase"], name="uppercase", element=eid)
        out["letter_spacing_pt"] = _number(data["letter_spacing_pt"], name="Letter spacing", lo=0, hi=10,
                                           element=eid)
        out["line_height"] = _number(data["line_height"], name="Line height", lo=1, hi=2, element=eid)
    elif kind == "image":
        out["source"] = _choice(data["source"], IMAGE_SOURCES[page.kind], name="source", element=eid)
        if out["source"] == "signature":
            signatory = data.get("signatory")
            if isinstance(signatory, bool) or not isinstance(signatory, int) or signatory < 1:
                raise LayoutError("signatory_required", "Choose whose signature this is.", element=eid)
            out["signatory"] = signatory
        elif "signatory" in raw:
            raise LayoutError("unknown_property", "Only a signature names a signatory.", element=eid)
    elif kind == "qr":
        if abs(out["w"] - out["h"]) > 0.01:
            raise LayoutError("qr_not_square", "The verification code must be square.", element=eid)
        if out["w"] < page.min_qr_mm - 0.01:
            raise LayoutError("qr_too_small",
                              f"The verification code must be at least {page.min_qr_mm:g} mm.", element=eid)
        out["color"] = _colour(data["color"], name="Code colour", element=eid)
    elif kind == "line":
        out["color"] = _colour(data["color"], name="Line colour", element=eid)
        out["stroke_mm"] = _number(data["stroke_mm"], name="Line weight", lo=0.1, hi=5, element=eid)
    else:
        out["fill"] = _colour(data["fill"], name="Fill", element=eid, allow_none=True)
        out["stroke"] = _colour(data["stroke"], name="Border colour", element=eid, allow_none=True)
        out["stroke_mm"] = _number(data["stroke_mm"], name="Border weight", lo=0, hi=5, element=eid)
        out["radius_mm"] = _number(data["radius_mm"], name="Corner radius", lo=0, hi=20, element=eid)
    return out


def _background(background, page: PageSize, *, label="Background") -> str:
    from apps.certificates.designs import CERTIFICATE_DESIGNS, ID_CARD_DESIGNS

    if not isinstance(background, str):
        raise LayoutError("invalid_background", f"Choose a {label.lower()}.")
    if background.startswith("design:"):
        key = background.split(":", 1)[1]
        designs = ID_CARD_DESIGNS if page.kind == "id_card" else CERTIFICATE_DESIGNS
        if key not in designs:
            raise LayoutError("invalid_background", "That design does not exist.")
        if page.key not in ("a4-landscape", "card-landscape"):
            raise LayoutError("invalid_background",
                              "The pack's artwork is landscape; use the frame for portrait pages.")
    elif background not in ("none", "frame"):
        raise LayoutError("invalid_background", f"{label} must be none, frame or a pack design.")
    return background


def _side(elements, size: PageSize) -> list[dict]:
    if not isinstance(elements, list):
        raise LayoutError("invalid_elements", "Elements must be a list.")
    return [_element(raw, size) for raw in elements]


def validate_layout(*, page, background, primary, accent, elements, back_background="",
                    back_elements=None) -> dict:
    """Clean and check a whole layout. Raises LayoutError on the first problem."""
    if page not in PAGES:
        raise LayoutError("invalid_page", f"Page must be one of: {', '.join(PAGES)}.")
    size = PAGES[page]
    background = _background(background, size)
    primary = _colour(primary, name="Main colour", element=None)
    accent = _colour(accent, name="Accent colour", element=None)
    back_elements = [] if back_elements is None else back_elements
    if size.kind == "certificate":
        if back_elements or back_background:
            raise LayoutError("no_back", "A certificate has one side.")
    else:
        back_background = _background(back_background or "none", size, label="Back background")
    if isinstance(elements, list) and isinstance(back_elements, list) \
            and len(elements) + len(back_elements) > MAX_ELEMENTS:
        raise LayoutError("too_many_elements", f"A layout holds at most {MAX_ELEMENTS} elements.")
    cleaned = _side(elements, size)
    back = _side(back_elements, size)
    every = cleaned + back
    ids = [e["id"] for e in every]
    if len(ids) != len(set(ids)):
        raise LayoutError("duplicate_id", "Two elements have the same id.")
    if sum(1 for e in every if e["type"] == "qr") > 1:
        raise LayoutError("one_qr", "A layout has at most one verification code.")
    if sum(1 for e in every if e["type"] == "image" and e["source"] == "photo") > 1:
        raise LayoutError("one_photo", "A card has at most one photo.")
    return {"page": page, "background": background, "primary": primary, "accent": accent,
            "elements": cleaned, "back_background": back_background if size.kind == "id_card" else "",
            "back_elements": back}


def starter_elements(page: str) -> list[dict]:
    """A sensible first layout, so a new layout is never a blank page."""
    p = PAGES[page]
    if p.kind == "id_card":
        return card_starter(page)[0]
    w, h = p.width_mm, p.height_mm
    cx = lambda width: round((w - width) / 2, 2)  # noqa: E731
    landscape = w > h
    top = 22 if landscape else 40
    g = 1 if landscape else 1.45  # spread the column on a tall page
    els = [
        {"id": "logo", "type": "image", "name": "School logo", "x": cx(22), "y": top, "w": 22, "h": 22},
        {"id": "school", "type": "text", "name": "School name", "text": "{{school_name}}",
         "x": cx(200 if landscape else 170), "y": round(top + 25 * g, 2), "w": 200 if landscape else 170, "h": 10,
         "size_pt": 16, "min_size_pt": 11, "bold": True, "uppercase": True, "letter_spacing_pt": 1.5},
        {"id": "title", "type": "text", "name": "Title", "text": "{{title}}",
         "x": cx(220 if landscape else 170), "y": round(top + 40 * g, 2), "w": 220 if landscape else 170, "h": 16,
         "size_pt": 28, "min_size_pt": 18, "uppercase": True, "letter_spacing_pt": 2},
        {"id": "presented", "type": "text", "name": "Presented to", "text": "This is presented to",
         "x": cx(160), "y": round(top + 60 * g, 2), "w": 160, "h": 7, "size_pt": 12, "min_size_pt": 9, "italic": True,
         "essential": False},
        {"id": "recipient", "type": "text", "name": "Recipient", "text": "{{recipient_name}}",
         "x": cx(230 if landscape else 180), "y": round(top + 68 * g, 2), "w": 230 if landscape else 180, "h": 22,
         "size_pt": 36, "min_size_pt": 22, "bold": True, "line_height": 1.15},
        {"id": "rule", "type": "line", "name": "Name rule", "x": cx(150), "y": round(top + 92 * g, 2), "w": 150,
         "h": 0.4},
        {"id": "wording", "type": "text", "name": "Wording", "text": "{{wording}}",
         "x": cx(210 if landscape else 170), "y": round(top + 95 * g, 2), "w": 210 if landscape else 170, "h": 22,
         "size_pt": 14, "min_size_pt": 10, "line_height": 1.4},
        {"id": "date", "type": "text", "name": "Award date", "text": "Awarded on {{award_date}}",
         "x": cx(120), "y": round(top + 119 * g, 2), "w": 120, "h": 7, "size_pt": 11, "min_size_pt": 8},
    ]
    sig_y = h - 42
    sig_w = 70 if landscape else 62
    for i, label in enumerate(("Headteacher", "Class teacher")):
        inset = 45 if landscape else 25
        x = inset if i == 0 else w - inset - sig_w
        els.append({"id": f"sig-line-{i + 1}", "type": "line", "name": f"{label} line", "x": x, "y": sig_y,
                    "w": sig_w, "h": 0.4})
        els.append({"id": f"sig-label-{i + 1}", "type": "text", "name": f"{label} label", "text": label,
                    "x": x, "y": sig_y + 2, "w": sig_w, "h": 6, "size_pt": 10, "min_size_pt": 8,
                    "essential": False})
    qr = 22
    els.append({"id": "qr", "type": "qr", "name": "Verification code", "x": round((w - qr) / 2, 2),
                "y": h - 16 - qr - 6, "w": qr, "h": qr})
    els.append({"id": "serial", "type": "text", "name": "Serial", "text": "Serial {{serial}}",
                "x": cx(100), "y": h - 20, "w": 100, "h": 5, "size_pt": 8, "min_size_pt": 7,
                "font": "sans"})
    return els


_PACK_TEXT = re.compile(r"<text(?P<attrs>[^>]*)>(?P<content>[^<]*)</text>")


def _pack_attr(attrs: str, name: str, default=""):
    m = re.search(rf'\s{name}="([^"]*)"', attrs)
    return m.group(1) if m else default


def starter_from_design(key: str) -> list[dict]:
    """
    Editable elements placed exactly where a pack design's own text sits, so
    its ornaments (rules, medals, signature lines) line up. The pack's sample
    text becomes fields; its demo serial and SAMPLE line become the serial.
    """
    from apps.certificates.designs import CERTIFICATE_DESIGNS
    from apps.certificates.designs.render import load_asset

    design = CERTIFICATE_DESIGNS[key]
    svg = load_asset(design.path)
    vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    k = PAGES["a4-landscape"].width_mm / float(vb.group(1))  # mm per pack unit
    pt = 72 / 25.4  # pt per mm
    page_w = PAGES["a4-landscape"].width_mm

    slots = [(m.group("attrs"), m.group("content").strip()) for m in _PACK_TEXT.finditer(svg)]
    elements: list[dict] = []
    wording_done = False
    for attrs, content in slots:
        size_u = float(_pack_attr(attrs, "font-size", "12"))
        size_mm = size_u * k
        baseline = float(_pack_attr(attrs, "y", "0")) * k
        cx = float(_pack_attr(attrs, "x", "0")) * k
        style = {
            "font": "serif" if "Serif" in _pack_attr(attrs, "font-family") else "sans",
            "bold": _pack_attr(attrs, "font-weight") in ("bold", "700", "800", "900"),
            "color": _pack_attr(attrs, "fill", "#1f2937").lower(),
            "letter_spacing_pt": round(float(_pack_attr(attrs, "letter-spacing", "0") or 0) * k * pt, 2),
            "size_pt": round(size_mm * pt * 2) / 2,
        }
        if not HEX.match(style["color"]):
            style["color"] = "#1f2937"

        def box(eid, name, text, width, lines=1, line_height=1.2, essential=True, minimum_u=None,
                centre_y=None, **extra):
            # Smallest sizes are the pack renderer's own, given in pack units.
            minimum = round(minimum_u * k * pt * 2) / 2 if minimum_u is not None else None
            h = round(size_mm * line_height * lines + 0.5, 2)
            mid = centre_y if centre_y is not None else baseline - 0.3 * size_mm
            x = max(round(cx - width / 2, 2), 0)
            width = min(width, page_w - x)
            el = {"id": eid, "type": "text", "name": name, "text": text, "x": x,
                  "y": round(mid - h / 2, 2), "w": round(width, 2), "h": h, **style,
                  "min_size_pt": minimum if minimum is not None else max(round(style["size_pt"] * 0.6), 6),
                  "line_height": line_height, "essential": essential, **extra}
            el["min_size_pt"] = min(el["min_size_pt"], el["size_pt"])
            elements.append(el)

        if content == "{{school_name}}":
            box("school", "School name", "{{school_name}}", 220)
        elif content == "{{school_motto}}":
            box("motto", "School motto", "{{school_motto}}", 200, essential=False)
        elif size_u == 34:
            box("title", "Title", "{{title}}", 240, uppercase=True, minimum_u=20)
        elif content == "{{recipient_name}}":
            box("recipient", "Recipient", "{{recipient_name}}", 245, minimum_u=26)
        elif content.startswith("{{achievement_line") and not wording_done:
            wording_done = True
            second = next((float(_pack_attr(a, "y")) for a, c in slots if c == "{{achievement_line_2}}"),
                          None)
            centre = ((baseline + second * k) / 2 if second else baseline) - 0.3 * size_mm
            box("wording", "Wording", "{{wording}}", 230, lines=3, line_height=1.35, minimum_u=12,
                centre_y=centre)
        elif content.startswith("{{achievement_line"):
            continue
        elif content == "{{award_date}}":
            box("date", "Award date", "Awarded on {{award_date}}", 150)
        elif "NOT VALID" in content:
            box("serial", "Serial", "SERIAL {{serial}}", 150, minimum_u=8)
        elif content.isupper() and cx > 0:
            eid = re.sub(r"[^a-z0-9]+", "-", content.lower()).strip("-")[:40] or "label"
            if any(e["id"] == eid for e in elements):
                eid = f"{eid}-{len(elements)}"[:40]
            box(eid, content.title(), content, 70 if cx < page_w * 0.4 or cx > page_w * 0.6 else 200,
                essential=False)

    # Where the pack renderer puts the code on an issued certificate.
    elements.append({"id": "qr", "type": "qr", "name": "Verification code",
                     "x": round(132 * k, 2), "y": round(630 * k, 2), "w": round(78 * k, 2),
                     "h": round(78 * k, 2)})
    return elements


# ----------------------------------------------------------------- ID cards


def _t(eid, name, text, x, y, w, h, size, minimum, **extra):
    return {"id": eid, "type": "text", "name": name, "text": text, "x": x, "y": y, "w": w, "h": h,
            "font": "sans", "size_pt": size, "min_size_pt": minimum, "align": "left", **extra}


def card_starter(page: str, *, primary="#14283e", accent="#b38b42") -> tuple[list[dict], list[dict]]:
    """A first front and back for a plain or framed card, inside the 3 mm safe area."""
    p = PAGES[page]
    w, h = p.width_mm, p.height_mm
    if w > h:  # landscape: photo left, details right
        front = [
            {"id": "logo", "type": "image", "name": "School logo", "x": 4, "y": 4, "w": 9, "h": 9},
            _t("school", "School name", "{{school_name}}", 15, 4.5, 66, 4.5, 9, 6, bold=True, color=primary),
            _t("card-title", "Card title", "{{card_title}}", 15, 9, 66, 3.6, 7, 6, color=accent,
               uppercase=True, letter_spacing_pt=0.5, essential=False),
            {"id": "photo", "type": "image", "name": "Photo", "source": "photo", "x": 4, "y": 16, "w": 22,
             "h": 29},
            _t("name", "Cardholder", "{{cardholder_name}}", 29, 16, 53, 9, 11, 7, bold=True, color=primary,
               line_height=1.1),
            _t("role", "Class or job title", "{{role_detail}}", 29, 25.5, 53, 5.6, 8, 6, valign="top"),
            _t("id-number", "ID number", "ID {{id_number}}", 29, 31.5, 53, 4, 8, 6),
            _t("expiry", "Valid until", "Valid until {{valid_until}}", 29, 36, 53, 4, 7, 6),
            _t("serial", "Card number", "Card {{card_number}}", 29, 40.5, 53, 4, 7, 6, color="#4b5563"),
        ]
        back = [
            _t("back-school", "School name", "{{school_name}}", 4, 4, 52, 5, 9, 6, bold=True, color=primary),
            _t("return", "If found", "If found, please return to the school office.", 4, 11, 52, 9, 7, 6,
               valign="top", essential=False),
            _t("contact", "School contact", "{{school_contact}}", 4, 21, 52, 8, 7, 6, valign="top",
               essential=False),
            _t("notice", "Notice", "This card does not by itself grant access.", 4, 31, 52, 7, 6.5, 6,
               valign="top", essential=False, color="#4b5563"),
            {"id": "qr", "type": "qr", "name": "Verification code", "x": 61, "y": 11, "w": 20, "h": 20},
            _t("back-serial", "Card number", "{{card_number}}", 59, 33, 23.5, 4, 7, 6, align="center"),
            {"id": "sig", "type": "line", "name": "Signature line", "x": 4, "y": 46, "w": 40, "h": 0.3},
            _t("sig-label", "Signature label", "Authorised signature", 4, 47, 40, 3.5, 6, 6,
               essential=False, color="#4b5563"),
        ]
    else:  # portrait: centred column
        cx = lambda width: round((w - width) / 2, 2)  # noqa: E731
        front = [
            {"id": "logo", "type": "image", "name": "School logo", "x": cx(10), "y": 4, "w": 10, "h": 10},
            _t("school", "School name", "{{school_name}}", cx(47), 15, 47, 5, 8, 6, bold=True, align="center",
               color=primary),
            _t("card-title", "Card title", "{{card_title}}", cx(47), 20.5, 47, 3.5, 6.5, 6, align="center",
               color=accent, uppercase=True, essential=False),
            {"id": "photo", "type": "image", "name": "Photo", "source": "photo", "x": cx(24), "y": 26,
             "w": 24, "h": 30},
            _t("name", "Cardholder", "{{cardholder_name}}", cx(47), 58, 47, 8, 10, 6.5, bold=True,
               align="center", color=primary, line_height=1.1),
            _t("role", "Class or job title", "{{role_detail}}", cx(47), 66.6, 47, 5.6, 7.5, 6, align="center",
               valign="top"),
            _t("id-number", "ID number", "ID {{id_number}}", cx(47), 72.6, 47, 3.8, 7, 6, align="center"),
            _t("expiry", "Valid until", "Valid until {{valid_until}}", cx(47), 76.8, 47, 3.8, 6.5, 6,
               align="center"),
        ]
        back = [
            _t("back-school", "School name", "{{school_name}}", cx(47), 5, 47, 5, 8, 6, bold=True,
               align="center", color=primary),
            {"id": "qr", "type": "qr", "name": "Verification code", "x": cx(22), "y": 13, "w": 22, "h": 22},
            _t("back-serial", "Card number", "{{card_number}}", cx(47), 36, 47, 4, 7, 6, align="center"),
            _t("return", "If found", "If found, please return to the school office.", cx(47), 43, 47, 8, 6.5,
               6, align="center", valign="top", essential=False),
            _t("contact", "School contact", "{{school_contact}}", cx(47), 52, 47, 8, 6.5, 6, align="center",
               valign="top", essential=False),
            _t("notice", "Notice", "This card does not by itself grant access.", cx(47), 61, 47, 6, 6, 6,
               align="center", valign="top", essential=False, color="#4b5563"),
            {"id": "sig", "type": "line", "name": "Signature line", "x": cx(36), "y": 75, "w": 36, "h": 0.3},
            _t("sig-label", "Signature label", "Authorised signature", cx(36), 76, 36, 3.5, 6, 6,
               align="center", essential=False, color="#4b5563"),
        ]
    return front, back


def card_starter_from_design(key: str) -> tuple[list[dict], list[dict]]:
    """
    Editable elements placed where a pack card's own text sits (1 pack unit is
    0.1 mm on every card), over that card's artwork with its text removed.
    """
    from apps.certificates.designs import ID_CARD_DESIGNS

    d = ID_CARD_DESIGNS[key]
    navy, ink, white = d.primary.lower(), "#14283e", "#ffffff"
    front = [
        _t("school", "School name", "{{school_name}}", 3.2, 3, 79, 3.6, 8.5, 6, bold=True, color=white,
           line_height=1.15),
        _t("card-title", "Card title", "{{card_title}}", 3.2, 7.4, 79, 3.4, 6.5, 6, color=white,
           uppercase=True, essential=False),
        {"id": "photo", "type": "image", "name": "Photo", "source": "photo", "x": 3.2, "y": 16.2,
         "w": 20.5, "h": 28.6},
        _t("label", "Cardholder label", "CARDHOLDER", 26.5, 16.2, 56, 2.9, 6, 6, bold=True, color=navy,
           essential=False),
        _t("name", "Cardholder", "{{cardholder_name}}", 26.5, 19.3, 56, 5.6, 10, 6.5, bold=True, color=navy,
           line_height=1.1),
        _t("role", "Class or job title", "{{role_detail}}", 26.5, 25.1, 56, 5.6, 7, 6, color=ink, valign="top"),
        _t("id-number", "ID number", "ID  {{id_number}}", 26.5, 30.9, 56, 3, 6.5, 6, color=ink),
        _t("expiry", "Valid until", "Valid: {{valid_until}}", 26.5, 34.1, 56, 3, 6, 6, color=ink),
        _t("serial", "Card number", "Card {{card_number}}", 26.5, 37.3, 56, 3, 6, 6, color=ink,
           essential=False),
        _t("footer", "Footer", "{{school_motto}}", 3.2, 49.6, 79.2, 3, 6, 6, align="center", color=white,
           essential=False),
    ]
    back = [
        _t("back-school", "School name", "{{school_name}}", 3.2, 3, 79, 3.6, 8.5, 6, bold=True, color=white,
           line_height=1.15),
        _t("back-title", "Card information", "CARD INFORMATION", 3.5, 16.3, 60, 3.2, 7, 6, bold=True,
           color=navy, essential=False),
        _t("return", "If found", "If found, please return to the school office.", 3.5, 21.2, 60, 3.2, 6.5, 6,
           color=ink, essential=False),
        _t("contact", "School contact", "Contact: {{school_contact}}", 3.5, 25.6, 60, 3, 6, 6, color=ink,
           essential=False),
        _t("back-serial", "Card number", "Card reference: {{card_number}}", 3.5, 29.9, 60, 3, 6, 6, color=ink),
        _t("notice", "Notice", "This card does not by itself grant access.", 3.5, 34.7, 60, 3, 6, 6,
           color=ink, essential=False),
        {"id": "qr", "type": "qr", "name": "Verification code", "x": 67.5, "y": 19, "w": 13.5, "h": 13.5},
    ]
    return front, back
