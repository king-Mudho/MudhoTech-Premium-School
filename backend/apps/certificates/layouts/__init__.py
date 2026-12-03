"""
Editable certificate layouts: bounded, structured element definitions.

The template editor never stores markup. A layout is a page size, a background
choice and a list of elements (text, logo, verification code, line, box), each
with a position and size in **millimetres**. `render.py` turns that into SVG
with a millimetre viewBox, so the editor preview, the issued artwork and the
printed page all use the same coordinates (design standards: "use physical
units for print layouts", "one canonical layout engine for preview and export").

`validate_layout` is the only way data gets in. It rejects unknown element
types, unknown fields, unknown placeholders, out-of-range numbers, colours
that are not plain hex, and anything off the page. It returns cleaned data.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: Bump when the drawing of layouts changes, so issued documents record which
#: revision of the engine drew them.
ENGINE_REVISION = "layout-2026.1"


@dataclass(frozen=True)
class PageSize:
    key: str
    label: str
    width_mm: float
    height_mm: float


PAGES = {
    p.key: p
    for p in (
        PageSize("a4-landscape", "A4 landscape", 297, 210),
        PageSize("a4-portrait", "A4 portrait", 210, 297),
    )
}

#: Design standards: "Safe text area: at least 10 mm inside trim".
SAFE_MARGIN_MM = 10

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

TOKEN = re.compile(r"\{\{\s*([a-z_]+)\s*\}\}")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
ELEMENT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")

ELEMENT_TYPES = ("text", "image", "qr", "line", "rect")
BACKGROUNDS = ("none", "frame", "design")
MAX_ELEMENTS = 60
MAX_TEXT = 600
#: Design standards: "test actual printed QR scanning". 18 mm scans reliably
#: from a phone at reading distance; smaller codes are refused.
MIN_QR_MM = 18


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
        bad = sorted({m.group(1) for m in TOKEN.finditer(text)} - set(FIELDS))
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
        out["source"] = _choice(data["source"], ("school_logo", "signature"), name="source", element=eid)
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
        if out["w"] < MIN_QR_MM:
            raise LayoutError("qr_too_small", f"The verification code must be at least {MIN_QR_MM} mm.",
                              element=eid)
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


def validate_layout(*, page, background, primary, accent, elements) -> dict:
    """Clean and check a whole layout. Raises LayoutError on the first problem."""
    from apps.certificates.designs import CERTIFICATE_DESIGNS

    if page not in PAGES:
        raise LayoutError("invalid_page", f"Page must be one of: {', '.join(PAGES)}.")
    size = PAGES[page]
    if not isinstance(background, str):
        raise LayoutError("invalid_background", "Choose a background.")
    if background.startswith("design:"):
        key = background.split(":", 1)[1]
        if key not in CERTIFICATE_DESIGNS:
            raise LayoutError("invalid_background", "That design does not exist.")
        if page != "a4-landscape":
            raise LayoutError("invalid_background",
                              "The pack's certificate artwork is landscape; use the frame for portrait pages.")
    elif background not in ("none", "frame"):
        raise LayoutError("invalid_background", "Background must be none, frame or a pack design.")
    primary = _colour(primary, name="Main colour", element=None)
    accent = _colour(accent, name="Accent colour", element=None)
    if not isinstance(elements, list):
        raise LayoutError("invalid_elements", "Elements must be a list.")
    if len(elements) > MAX_ELEMENTS:
        raise LayoutError("too_many_elements", f"A layout holds at most {MAX_ELEMENTS} elements.")
    cleaned = [_element(raw, size) for raw in elements]
    ids = [e["id"] for e in cleaned]
    if len(ids) != len(set(ids)):
        raise LayoutError("duplicate_id", "Two elements have the same id.")
    if sum(1 for e in cleaned if e["type"] == "qr") > 1:
        raise LayoutError("one_qr", "A layout has at most one verification code.")
    return {"page": page, "background": background, "primary": primary, "accent": accent,
            "elements": cleaned}


def starter_elements(page: str) -> list[dict]:
    """A sensible first layout, so a new layout is never a blank page."""
    p = PAGES[page]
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
