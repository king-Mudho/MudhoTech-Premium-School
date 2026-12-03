"""
The certificate template editor: layouts, their versions, and drawing them.

BR-CRT-013  A layout is saved only as validated, bounded element data (no
            markup). Every save is a new numbered version; versions are never
            edited, and restoring an old one writes a new version.
BR-CRT-014  A template uses one exact layout version. Editing the layout does
            not restyle the template until the template is moved to the newer
            version.
BR-CRT-015  A template may only use a layout version whose sample has no
            problems (text that cannot fit, essential items outside the 10 mm
            safe area). Issuing refuses a certificate whose real values cause a
            problem, rather than printing overflowing text.
BR-CRT-016  A layout cannot be deleted while any template uses one of its
            versions. Archive it instead.
BR-CRT-024  An ID-card layout has a front and a back on a CR80 card and may
            print only the card fields (no address, birth date, phone,
            medical or guardian details). The same checks apply to both sides.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db import transaction
from django.utils import timezone

from apps.certificates.layouts import (
    CARD_SAMPLE_VALUES,
    CARD_STRESS_VALUES,
    ENGINE_REVISION,
    PAGES,
    SAMPLE_VALUES,
    STRESS_VALUES,
    LayoutError,
    card_starter,
    card_starter_from_design,
    starter_elements,
    starter_from_design,
    validate_layout,
)
from apps.certificates.layouts.render import draw
from apps.certificates.models import CertificateLayout, CertificateLayoutVersion
from apps.certificates.services.issuing_service import CertificateError

STARTS = ("blank-landscape", "blank-portrait", "frame-landscape", "frame-portrait")
CARD_STARTS = ("card-blank-landscape", "card-blank-portrait", "card-frame-landscape", "card-frame-portrait")
SIDES = ("front", "back")


def _layout_error(exc: LayoutError) -> CertificateError:
    message = exc.message if not exc.element else f"{exc.element}: {exc.message}"
    err = CertificateError(exc.code, message)
    err.element = exc.element
    return err


def clean(data: dict) -> dict:
    try:
        return validate_layout(
            page=data.get("page"), background=data.get("background"),
            primary=data.get("primary"), accent=data.get("accent"),
            elements=data.get("elements"), back_background=data.get("back_background") or "",
            back_elements=data.get("back_elements") or [],
        )
    except LayoutError as exc:
        raise _layout_error(exc) from exc


def _school():
    from apps.schoolsettings.models import School

    return School.load()


def _display_date(value) -> str:
    return f"{value.day} {value:%B %Y}" if value else ""


def _contact(school) -> str:
    return " · ".join(v for v in (school.phone, school.email, school.website) if v)


def kind_of(layout: dict) -> str:
    return PAGES[layout["page"]].kind


def sample_values(*, stress=False, title="", wording="", kind="certificate") -> dict:
    school = _school()
    if kind == "id_card":
        base = dict(CARD_STRESS_VALUES if stress else CARD_SAMPLE_VALUES)
        if title and not stress:
            base["card_title"] = title
        return {**base, "school_name": school.name, "school_motto": school.motto,
                "school_contact": _contact(school) or "Phone and email from school settings"}
    base = dict(STRESS_VALUES if stress else SAMPLE_VALUES)
    if title and not stress:
        base["title"] = title
    if wording and not stress:
        base["wording"] = wording
    base.setdefault("award_date", _display_date(timezone.localdate()))
    return {**base, "school_name": school.name, "school_motto": school.motto}


def signatory_ids(layout: dict) -> list[int]:
    every = layout["elements"] + (layout.get("back_elements") or [])
    return sorted({e["signatory"] for e in every if e["type"] == "image" and e.get("source") == "signature"})


def active_signatures(layout: dict) -> dict:
    """Signature images for the layout's signatories who are active now."""
    from apps.certificates.models import Signatory

    ids = signatory_ids(layout)
    if not ids:
        return {}
    return {s.pk: (bytes(s.signature_png), s.width_px, s.height_px)
            for s in Signatory.objects.filter(pk__in=ids, is_active=True)}


@dataclass
class Preview:
    svg: str
    findings: list[dict]
    fitted: dict
    width_mm: float
    height_mm: float
    #: ID cards only: the back. Findings say which side they are on.
    back_svg: str = ""


def _draw_sides(layout: dict, **kwargs):
    """Draw each side the layout has. Returns {side: Drawn}."""
    sides = SIDES if kind_of(layout) == "id_card" else ("front",)
    return {side: draw(layout, side=side, **kwargs) for side in sides}


def _first_problem(drawn: dict):
    for side, d in drawn.items():
        if d.problems:
            return side, d.problems[0]
    return None, None


def preview(data: dict, *, stress=False, title="", wording="") -> Preview:
    """Draw unsaved layout data with sample values. Never issues anything."""
    layout = clean(data)
    if kind_of(layout) == "id_card":
        drawn = _draw_sides(layout, values=sample_values(stress=stress, title=title, kind="id_card"),
                            sample=True, logo=_school().logo, signatures=active_signatures(layout))
        page = PAGES[layout["page"]]
        findings = [{**f.as_dict(), "side": side} for side, d in drawn.items() for f in d.findings]
        return Preview(svg=drawn["front"].svg, back_svg=drawn["back"].svg, findings=findings,
                       fitted={**drawn["front"].fitted, **drawn["back"].fitted},
                       width_mm=page.width_mm, height_mm=page.height_mm)
    if layout["background"].startswith("design:") and not (title and wording):
        # A layout on pack artwork previews with that design's own title and wording.
        from apps.certificates.designs import CERTIFICATE_DESIGNS

        design = CERTIFICATE_DESIGNS[layout["background"].split(":", 1)[1]]
        title = title or design.title
        wording = wording or design.default_wording
    drawn = draw(layout, values=sample_values(stress=stress, title=title, wording=wording),
                 sample=True, logo=_school().logo, signatures=active_signatures(layout))
    page = PAGES[layout["page"]]
    return Preview(svg=drawn.svg, findings=[{**f.as_dict(), "side": "front"} for f in drawn.findings],
                   fitted=drawn.fitted, width_mm=page.width_mm, height_mm=page.height_mm)


def _start(start: str):
    from apps.certificates.designs import CERTIFICATE_DESIGNS, ID_CARD_DESIGNS

    if start.startswith("card-design:"):
        key = start.split(":", 1)[1]
        if key not in ID_CARD_DESIGNS:
            raise CertificateError("invalid_start", "That card design does not exist.")
        d = ID_CARD_DESIGNS[key]
        front, back = card_starter_from_design(key)
        return {"page": "card-landscape", "background": f"design:{key}", "primary": d.primary.lower(),
                "accent": d.accent.lower(), "elements": front, "back_background": f"design:{key}",
                "back_elements": back}
    if start in CARD_STARTS:
        _, style, orientation = start.split("-")
        page = f"card-{orientation}"
        front, back = card_starter(page)
        bg = "frame" if style == "frame" else "none"
        return {"page": page, "background": bg, "primary": "#14283e", "accent": "#b38b42",
                "elements": front, "back_background": bg, "back_elements": back}
    if start.startswith("design:"):
        key = start.split(":", 1)[1]
        if key not in CERTIFICATE_DESIGNS:
            raise CertificateError("invalid_start", "That design does not exist.")
        d = CERTIFICATE_DESIGNS[key]
        return {"page": "a4-landscape", "background": start, "primary": d.primary, "accent": d.accent,
                "elements": starter_from_design(key)}
    if start not in STARTS:
        raise CertificateError("invalid_start", "Start from a pack design, a frame or a plain page.")
    style, orientation = start.split("-")
    page = f"a4-{orientation}"
    return {"page": page, "background": "frame" if style == "frame" else "none",
            "primary": "#14283e", "accent": "#b38b42", "elements": starter_elements(page)}


def _write_version(layout, data: dict, *, note: str, user) -> CertificateLayoutVersion:
    last = layout.versions.order_by("-number").values_list("number", flat=True).first() or 0
    return CertificateLayoutVersion.objects.create(
        layout=layout, number=last + 1, note=note[:200], engine_revision=ENGINE_REVISION,
        created_by=user, **data,
    )


@transaction.atomic
def create_layout(*, name: str, description: str = "", start: str, user=None) -> CertificateLayout:
    name = (name or "").strip()
    if not name:
        raise CertificateError("name_required", "Give the layout a name.")
    if CertificateLayout.objects.filter(name__iexact=name).exists():
        raise CertificateError("name_taken", "A layout with that name already exists.")
    data = clean(_start(start))
    layout = CertificateLayout.objects.create(name=name, description=description.strip()[:300],
                                              kind=kind_of(data), created_by=user, updated_by=user)
    _write_version(layout, data, note="Created", user=user)
    return layout


@transaction.atomic
def save_version(*, layout: CertificateLayout, data: dict, note: str = "", user=None):
    """
    BR-CRT-013. Returns (version, created). Saving data identical to the latest
    version writes nothing.
    """
    layout = CertificateLayout.objects.select_for_update().get(pk=layout.pk)
    if layout.is_archived:
        raise CertificateError("layout_archived", "This layout is archived. Restore it before editing.")
    cleaned = clean(data)
    if kind_of(cleaned) != layout.kind:
        raise CertificateError(
            "wrong_kind",
            "An ID-card layout stays on a card page and a certificate layout on an A4 page.",
        )
    latest = layout.latest_version
    if latest is not None and latest.as_layout() == cleaned:
        return latest, False
    version = _write_version(layout, cleaned, note=note.strip(), user=user)
    layout.updated_by = user
    layout.save(update_fields=["updated_by", "updated_at"])
    return version, True


@transaction.atomic
def restore_version(*, layout: CertificateLayout, number: int, user=None) -> CertificateLayoutVersion:
    old = layout.versions.filter(number=number).first()
    if old is None:
        raise CertificateError("not_found", "That version does not exist.")
    version, created = save_version(layout=layout, data=old.as_layout(),
                                    note=f"Restored version {number}", user=user)
    return version


@transaction.atomic
def duplicate_layout(*, layout: CertificateLayout, name: str, user=None) -> CertificateLayout:
    name = (name or "").strip()
    if not name:
        raise CertificateError("name_required", "Give the copy a name.")
    if CertificateLayout.objects.filter(name__iexact=name).exists():
        raise CertificateError("name_taken", "A layout with that name already exists.")
    source = layout.latest_version
    copy = CertificateLayout.objects.create(name=name, description=layout.description, kind=layout.kind,
                                            created_by=user, updated_by=user)
    _write_version(copy, source.as_layout(), note=f"Copied from {layout.name} v{source.number}", user=user)
    return copy


def set_archived(*, layout: CertificateLayout, archived: bool, user=None) -> CertificateLayout:
    layout.is_archived = archived
    layout.updated_by = user
    layout.save(update_fields=["is_archived", "updated_by", "updated_at"])
    return layout


def delete_layout(*, layout: CertificateLayout):
    """BR-CRT-016."""
    from apps.certificates.models import CertificateTemplate, IdCardTemplate

    names = list(CertificateTemplate.objects.filter(layout_version__layout=layout).values_list("name", flat=True)[:3])
    names += list(IdCardTemplate.objects.filter(layout_version__layout=layout).values_list("name", flat=True)[:3])
    if names:
        names = ", ".join(names[:3])
        raise CertificateError("layout_in_use",
                               f"Templates use this layout ({names}). Archive it instead.")
    layout.delete()


def require_usable(version: CertificateLayoutVersion):
    """BR-CRT-015. A template may only use a version whose sample draws cleanly."""
    layout = version.as_layout()
    drawn = _draw_sides(layout, values=sample_values(kind=kind_of(layout)), sample=True, logo=None,
                        show_placeholders=False, signatures=active_signatures(layout))
    side, first = _first_problem(drawn)
    if first is not None:
        where = f" ({side})" if kind_of(layout) == "id_card" else ""
        raise CertificateError(
            "layout_has_problems",
            f"{version} has layout problems{where}: {first.message} Fix them in the editor first.",
        )


# ----------------------------------------------------------------- issuing


def _notes(findings) -> list[str]:
    """The warnings as sentences for the person issuing, each once."""
    return list(dict.fromkeys(f.message for f in findings))


@dataclass
class Rendered:
    svg: str
    warnings: list[str]
    #: The same warnings as sentences, for the person issuing.
    notes: list[str] = field(default_factory=list)


def render_for_template(*, template, recipient_name: str, wording: str, issued_on, serial="",
                        verify_url="", sample=True) -> Rendered:
    """Draw a template's pinned layout version for one recipient."""
    version = template.layout_version
    school = _school()
    values = {
        "recipient_name": recipient_name,
        "title": template.design_title or template.name,
        "wording": wording,
        "school_name": school.name,
        "school_motto": school.motto,
        "award_date": _display_date(issued_on or timezone.localdate()),
        "serial": serial or ("SAMPLE" if sample else ""),
    }
    if not sample and not verify_url:
        raise CertificateError("unissued", "An issued certificate needs a verification link.")
    layout = version.as_layout()
    drawn = draw(layout, values=values, sample=sample, logo=school.logo,
                 verify_url=verify_url, show_placeholders=sample, signatures=active_signatures(layout))
    if drawn.problems:
        raise CertificateError("layout_problem", drawn.problems[0].message)
    return Rendered(svg=drawn.svg, warnings=[f.code for f in drawn.warnings], notes=_notes(drawn.warnings))


@dataclass
class RenderedCard:
    front: str
    back: str
    warnings: list[str]
    notes: list[str] = field(default_factory=list)


def render_card_for_template(*, template, values: dict, photo=None, verify_url="",
                             sample=True) -> RenderedCard:
    """
    Draw an ID-card template's pinned layout version (front and back) for one
    cardholder. ``values`` holds the card fields (BR-CRT-024); the school's
    own details are added here.
    """
    version = template.layout_version
    school = _school()
    filled = {**{k: "" for k in CARD_SAMPLE_VALUES}, **values,
              "school_name": school.name, "school_motto": school.motto, "school_contact": _contact(school)}
    if sample:
        filled["card_number"] = filled.get("card_number") or "SAMPLE"
    elif not verify_url:
        raise CertificateError("unissued", "An issued card needs a verification link.")
    layout = version.as_layout()
    drawn = _draw_sides(layout, values=filled, sample=sample, logo=school.logo, verify_url=verify_url,
                        show_placeholders=sample, signatures=active_signatures(layout), photo=photo)
    side, first = _first_problem(drawn)
    if first is not None:
        raise CertificateError("layout_problem", f"Card {side}: {first.message}")
    found = [f for d in drawn.values() for f in d.warnings]
    return RenderedCard(front=drawn["front"].svg, back=drawn["back"].svg,
                        warnings=[f.code for f in found], notes=_notes(found))


def page_size(version: CertificateLayoutVersion):
    page = PAGES[version.page]
    return page.width_mm, page.height_mm
