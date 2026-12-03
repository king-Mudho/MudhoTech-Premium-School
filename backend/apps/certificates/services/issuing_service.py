"""
Rendering a template, issuing the document, and keeping the record.

Legacy produced documents from four unguarded methods, took the learner id off
the URL, and recorded nothing about what had been handed over.

BR-CRT-001  A template's placeholders must be ones the system can resolve.
BR-CRT-002  Issuing a document records who got it, when, and from which template.
BR-CRT-003  The rendered text is stored, so a later template edit cannot restate it.
BR-CRT-004  A document is revoked, never deleted.
BR-CRT-005  An ID card expires; a certificate does not.
BR-CRT-006  An ID card prints only fields the school chose to show.
BR-CRT-007  A designed document freezes its finished artwork and its SHA-256 at issue.
BR-CRT-008  Every issued document has an opaque verification token; the public
            check reveals only status, type, serial, dates, school and initials.
BR-CRT-009  A repeated issue request with the same request key returns the
            document already issued; it never issues a second one.
BR-CRT-010  Cards and certificates are issued only to active learners and staff.
BR-CRT-011  A designed ID card never carries address, birth date, medical or
            guardian details, whatever the template's field list says.

Designs are reviewed before they issue anything: BR-CRT-020..023 in
`template_lifecycle`.
"""

from __future__ import annotations

import hashlib
import re

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.certificates.models import (
    ID_CARD_FIELDS,
    ID_CARD_PRIVATE_FIELDS,
    new_verification_token,
    Audience,
    CertificateTemplate,
    DocumentKind,
    IdCardTemplate,
    IssuedDocument,
    LEARNER_TOKENS,
    STAFF_TOKENS,
)

#: `[token]` — the placeholder syntax legacy used, kept so wording carries over.
TOKEN_PATTERN = re.compile(r"\[([a-z_]+)\]")


class CertificateError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def tokens_for(audience) -> dict:
    return LEARNER_TOKENS if audience == Audience.LEARNER else STAFF_TOKENS


def unknown_tokens(body, audience) -> list:
    """
    ★ BR-CRT-001. Placeholders the system cannot resolve.

    Legacy accepted any `[token]` and printed unknown ones **literally** onto
    the certificate, so a typo reached the recipient as `[addres]`.
    """
    known = tokens_for(audience)
    return sorted({t for t in TOKEN_PATTERN.findall(body) if t not in known})


@transaction.atomic
def save_certificate_template(*, template=None, audience=None, body=None, **fields):
    """
    Create or update a certificate template, refusing unknown placeholders.
    """
    audience = audience or (template.audience if template else Audience.LEARNER)
    body = body if body is not None else (template.body if template else "")

    bad = unknown_tokens(body, audience)
    if bad:
        known = ", ".join(sorted(tokens_for(audience)))
        raise CertificateError(
            "unknown_tokens",
            f"This template uses placeholders the system cannot fill: "
            f"{', '.join('[' + t + ']' for t in bad)}. Available: {known}.",
        )

    design = fields.get("design", template.design if template else "")
    layout_version = fields.get("layout_version", template.layout_version if template else None)
    if design and layout_version is not None:
        raise CertificateError(
            "design_or_layout",
            "Use either a pack design or an editor layout for a template, not both.",
        )
    if layout_version is not None and (template is None or layout_version.pk != template.layout_version_id):
        from apps.certificates.services import layout_service

        if layout_version.layout.is_archived:
            raise CertificateError("layout_archived", "That layout is archived.")
        if layout_version.layout.kind != "certificate":
            raise CertificateError("wrong_kind", "That is an ID-card layout; choose a certificate layout.")
        layout_service.require_usable(layout_version)  # BR-CRT-015

    from apps.certificates.services import template_lifecycle

    fields.pop("status", None)  # review status changes only through template_lifecycle
    fields.pop("is_active", None)
    if template is None:
        template = CertificateTemplate.objects.create(audience=audience, body=body, **fields)
        template_lifecycle.after_save(template, created=True, changed=[], user=fields.get("created_by"))
        return template

    changed = template_lifecycle.printing_changes(template, {"audience": audience, "body": body, **fields})
    template.audience = audience
    template.body = body
    for key, value in fields.items():
        setattr(template, key, value)
    template.save()
    template_lifecycle.after_save(template, created=False, changed=changed, user=fields.get("updated_by"))
    return template


@transaction.atomic
def save_id_card_template(*, template=None, visible_fields=None, **fields):
    """
    BR-CRT-006. Which fields to print is a validated set.

    ★ Legacy froze this into nine `enable_* tinyint(1)` columns, so printing one
    more thing required a schema migration.
    """
    design = fields.get("design", template.design if template else "")
    audience = fields.get("audience", template.audience if template else Audience.LEARNER)
    layout_version = fields.get("layout_version", template.layout_version if template else None)
    if design and layout_version is not None:
        raise CertificateError(
            "design_or_layout",
            "Use either a pack card design or an editor layout for a card, not both.",
        )
    if layout_version is not None and (template is None or layout_version.pk != template.layout_version_id):
        from apps.certificates.services import layout_service

        if layout_version.layout.is_archived:
            raise CertificateError("layout_archived", "That layout is archived.")
        if layout_version.layout.kind != "id_card":
            raise CertificateError("wrong_kind", "That is a certificate layout; choose an ID-card layout.")
        layout_service.require_usable(layout_version)  # BR-CRT-015, both sides
    if design:
        from apps.certificates.designs import ID_CARD_DESIGNS

        if ID_CARD_DESIGNS[design].audience != audience:
            raise CertificateError(
                "design_audience_mismatch",
                f"The {ID_CARD_DESIGNS[design].title} design is for "
                f"{ID_CARD_DESIGNS[design].audience} cards; this template is for {audience} cards.",
            )
    if visible_fields is not None:
        bad = sorted(set(visible_fields) - set(ID_CARD_FIELDS))
        if bad:
            raise CertificateError(
                "unknown_fields",
                f"An ID card cannot print: {', '.join(bad)}. "
                f"Available: {', '.join(sorted(ID_CARD_FIELDS))}.",
            )
        fields["visible_fields"] = list(visible_fields)

    from apps.certificates.services import template_lifecycle

    fields.pop("status", None)
    fields.pop("is_active", None)
    if template is None:
        template = IdCardTemplate.objects.create(**fields)
        template_lifecycle.after_save(template, created=True, changed=[], user=fields.get("created_by"))
        return template

    changed = template_lifecycle.printing_changes(template, fields)
    for key, value in fields.items():
        setattr(template, key, value)
    template.save()
    template_lifecycle.after_save(template, created=False, changed=changed, user=fields.get("updated_by"))
    return template


# ------------------------------------------------------------------ rendering


def _learner_values(learner, *, issued_on, serial):
    from apps.schoolsettings.models import School

    enrolment = (
        learner.enrolments.select_related("class_section").order_by("-id").first()
    )
    guardian = learner.guardians.first()
    return {
        "name": learner.full_name,
        "admission_no": learner.admission_no,
        "first_name": learner.first_name,
        "last_name": learner.last_name,
        "dob": learner.date_of_birth.isoformat() if learner.date_of_birth else "",
        "gender": learner.get_gender_display(),
        "class": str(enrolment.class_section) if enrolment else "",
        "guardian": guardian.full_name if guardian else "",
        "address": learner.current_address or "",
        "admitted_on": learner.admitted_on.isoformat() if learner.admitted_on else "",
        "issued_on": issued_on.isoformat(),
        "school_name": School.load().name,
        "serial": serial,
    }


def _staff_values(staff, *, issued_on, serial):
    from apps.schoolsettings.models import School

    return {
        "name": staff.full_name,
        "employee_id": staff.employee_id,
        "first_name": staff.user.first_name if staff.user_id else "",
        "last_name": staff.user.last_name if staff.user_id else "",
        "designation": staff.designation.name if staff.designation_id else "",
        "department": staff.department.name if staff.department_id else "",
        "joined_on": staff.joined_on.isoformat() if staff.joined_on else "",
        "issued_on": issued_on.isoformat(),
        "school_name": School.load().name,
        "serial": serial,
    }


def render(*, template, learner=None, staff=None, issued_on=None, serial=""):
    """
    Resolve a template's placeholders for one recipient.

    The school's name comes from the school profile, not from a copy on the
    template — legacy duplicated it onto every ID card, so renaming the school
    left old ones wrong.
    """
    issued_on = issued_on or timezone.localdate()

    if template.audience == Audience.LEARNER:
        if learner is None:
            raise CertificateError(
                "learner_required", f"{template.name} is a learner template."
            )
        values = _learner_values(learner, issued_on=issued_on, serial=serial)
    else:
        if staff is None:
            raise CertificateError(
                "staff_required", f"{template.name} is a staff template."
            )
        values = _staff_values(staff, issued_on=issued_on, serial=serial)

    def substitute(match):
        return str(values.get(match.group(1), match.group(0)))

    return TOKEN_PATTERN.sub(substitute, template.body)


# ------------------------------------------------------------------- designs


def verify_url(token: str) -> str:
    """The public verification link printed on, and encoded in, a document."""
    base = getattr(settings, "PUBLIC_SITE_URL", "").rstrip("/")
    return f"{base}/verify/{token}"


def _display_date(value) -> str:
    return f"{value.day} {value:%B %Y}" if value else ""


def _school_bits():
    from apps.schoolsettings.models import School

    school = School.load()
    contact = school.phone or school.email or school.website or ""
    return school, contact


def _design_error(exc) -> CertificateError:
    return CertificateError(exc.code, exc.message)


def pack_notes(codes) -> list[str]:
    """The pack renderer's warning codes as sentences for the person issuing."""
    notes = []
    for code in codes:
        if code == "no_photo":
            note = "This cardholder has no usable photo; an outline prints where it goes."
        elif code.endswith("_shrunk"):
            note = f"The {code[:-len('_shrunk')].replace('_', ' ')} was printed smaller to fit."
        else:
            note = code.replace("_", " ").capitalize() + "."
        if note not in notes:
            notes.append(note)
    return notes


def notes_for(rendered) -> list[str]:
    """Readable warnings from either renderer."""
    return list(getattr(rendered, "notes", None) or pack_notes(rendered.warnings))


def render_certificate_artwork(*, template, recipient_name, wording, issued_on,
                               serial="", token="", sample=True):
    """Finished certificate SVG for a template with a pack design or an editor layout."""
    if template.layout_version_id:
        from apps.certificates.services import layout_service

        return layout_service.render_for_template(
            template=template, recipient_name=recipient_name, wording=(wording or "").strip(),
            issued_on=issued_on, serial=serial, verify_url=verify_url(token) if token else "",
            sample=sample,
        )
    from apps.certificates.designs import CERTIFICATE_DESIGNS
    from apps.certificates.designs.render import DesignError, render_certificate

    design = CERTIFICATE_DESIGNS[template.design]
    school, _ = _school_bits()
    try:
        return render_certificate(
            design,
            school_name=school.name,
            school_motto=school.motto,
            title=template.design_title or design.title,
            recipient_name=recipient_name,
            wording=(wording or "").strip() or design.default_wording,
            award_date_label=f"Awarded on {_display_date(issued_on or timezone.localdate())}",
            serial=serial,
            verify_url=verify_url(token) if token else "",
            sample=sample,
        )
    except DesignError as exc:
        raise _design_error(exc) from exc


def _role_detail(*, learner=None, staff=None) -> str:
    if learner is not None:
        enrolment = (
            learner.enrolments.select_related("class_section")
            .filter(is_active=True).order_by("-id").first()
        ) or learner.enrolments.select_related("class_section").order_by("-id").first()
        return str(enrolment.class_section) if enrolment else ""
    parts = [
        staff.designation.name if staff.designation_id else "",
        staff.department.name if staff.department_id else "",
    ]
    return " · ".join(p for p in parts if p)


def card_layout_values(*, template, cardholder_name, role_detail, id_number, card_number,
                       valid_until, issued_on) -> dict:
    """BR-CRT-024. Every value an ID-card layout may print, and nothing else."""
    return {
        "cardholder_name": cardholder_name,
        "role_detail": role_detail,
        "id_number": id_number,
        "card_number": card_number,
        "valid_until": _display_date(valid_until) if valid_until else "No expiry",
        "issued_on": _display_date(issued_on) if issued_on else "",
        "card_title": template.title or template.name,
    }


def render_id_card_artwork(*, template, cardholder_name, role_detail, card_number,
                           valid_until, photo=None, token="", sample=True, id_number="", issued_on=None,
                           photo_field=None):
    """
    Finished front and back SVG (a ``RenderedCard``) for an ID card template
    with a pack design or an editor layout. ``photo`` is the pack renderer's data URI; a layout
    crops ``photo_field`` (the image) to its own photo box.
    """
    if template.layout_version_id:
        from apps.certificates.services import layout_service

        return layout_service.render_card_for_template(
            template=template,
            values=card_layout_values(template=template, cardholder_name=cardholder_name,
                                      role_detail=role_detail, id_number=id_number, card_number=card_number,
                                      valid_until=valid_until, issued_on=issued_on),
            photo=photo_field, verify_url=verify_url(token) if token else "", sample=sample,
        )

    from apps.certificates.designs import ID_CARD_DESIGNS
    from apps.certificates.designs.render import DesignError, render_id_card

    design = ID_CARD_DESIGNS[template.design]
    school, contact = _school_bits()
    common = dict(
        school_name=school.name,
        school_contact=contact,
        cardholder_name=cardholder_name,
        role_detail=role_detail,
        card_number=card_number,
        validity_label=_display_date(valid_until) if valid_until else "No expiry",
        verify_url=verify_url(token) if token else "",
        sample=sample,
    )
    from apps.certificates.services.layout_service import RenderedCard

    try:
        front = render_id_card(design, side="front", photo=photo, **common)
        back = render_id_card(design, side="back", **common)
    except DesignError as exc:
        raise _design_error(exc) from exc
    codes = [*front.warnings, *back.warnings]
    return RenderedCard(front=front.svg, back=back.svg, warnings=codes, notes=pack_notes(codes))


def _sha256(*parts: str) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
    return digest.hexdigest()


def _existing_for_key(request_key):
    if not request_key:
        return None
    return IssuedDocument.objects.filter(request_key=request_key).first()


def _require_active(*, learner=None, staff=None):
    if learner is not None and not learner.is_active:
        raise CertificateError(
            "recipient_inactive", f"{learner.full_name} has been withdrawn and cannot be issued documents."
        )
    if staff is not None and not staff.is_active:
        raise CertificateError(
            "recipient_inactive", f"{staff.full_name} is no longer active staff and cannot be issued documents."
        )


# ------------------------------------------------------------------- issuing


@transaction.atomic
def issue_certificate(
    *, template, learner=None, staff=None, issued_on=None, note="", user=None,
    request_key=None,
) -> IssuedDocument:
    """
    ★ BR-CRT-002/003. Produce a certificate **and record that it was produced**.

    Legacy's `generate($student, $class, $certificate)` rendered a view from a
    learner id taken off the URL, with no permission check, and wrote nothing
    down. Nobody could later say a certificate had been issued at all.
    """
    from apps.schoolsettings.services import numbering_service

    from apps.certificates.services.template_lifecycle import require_issuable

    require_issuable(template)  # BR-CRT-020
    if (learner is None) == (staff is None):
        raise CertificateError(
            "one_recipient",
            "A document is issued to a learner or to a staff member.",
        )

    existing = _existing_for_key(request_key)
    if existing is not None:
        return existing
    _require_active(learner=learner, staff=staff)

    issued_on = issued_on or timezone.localdate()
    serial = numbering_service.allocate("certificate")
    body = render(
        template=template,
        learner=learner,
        staff=staff,
        issued_on=issued_on,
        serial=serial,
    )
    token = new_verification_token()
    front = ""
    if template.design and not body.strip():
        # Freeze the wording actually printed: the design's own.
        from apps.certificates.designs import CERTIFICATE_DESIGNS

        body = CERTIFICATE_DESIGNS[template.design].default_wording
    if template.design or template.layout_version_id:
        recipient = learner.full_name if learner is not None else staff.full_name
        rendered = render_certificate_artwork(
            template=template, recipient_name=recipient, wording=body,
            issued_on=issued_on, serial=serial, token=token, sample=False,
        )
        front, notes = rendered.svg, notes_for(rendered)
    else:
        notes = []

    return _with_notes(_create_once(
        request_key,
        serial=serial,
        verification_token=token,
        rendered_svg=front,
        artwork_sha256=_sha256(front) if front else "",
        kind=DocumentKind.CERTIFICATE,
        learner=learner,
        staff=staff,
        certificate_template=template,
        issued_on=issued_on,
        issued_by=user,
        rendered_body=body,
        rendered_design={"template_name": template.name,
                         "center_header": template.center_header,
                         "center_footer": template.center_footer,
                         **_design_record(template)},
        note=note,
        created_by=user,
        updated_by=user,
    ), notes)


@transaction.atomic
def issue_id_card(
    *, template, learner=None, staff=None, issued_on=None, note="", user=None,
    request_key=None,
) -> IssuedDocument:
    """
    BR-CRT-005. An ID card expires; a certificate does not.

    Legacy had no notion of expiry, so a card printed in Grade 1 was as valid as
    one printed yesterday.
    """
    from dateutil.relativedelta import relativedelta

    from apps.schoolsettings.services import numbering_service

    from apps.certificates.services.template_lifecycle import require_issuable

    require_issuable(template)  # BR-CRT-020
    if (learner is None) == (staff is None):
        raise CertificateError(
            "one_recipient",
            "A document is issued to a learner or to a staff member.",
        )
    if template.audience == Audience.LEARNER and learner is None:
        raise CertificateError("learner_required", f"{template.name} is a learner template.")
    if template.audience == Audience.STAFF and staff is None:
        raise CertificateError("staff_required", f"{template.name} is a staff template.")

    existing = _existing_for_key(request_key)
    if existing is not None:
        return existing
    _require_active(learner=learner, staff=staff)

    issued_on = issued_on or timezone.localdate()
    card_body = _card_body(template, learner=learner, staff=staff, issued_on=issued_on)
    serial = numbering_service.allocate("id_card")
    valid_until = issued_on + relativedelta(months=template.valid_months)
    token = new_verification_token()
    front = back = ""
    notes = []
    if template.design or template.layout_version_id:
        front, back, notes = _card_artwork(template, learner=learner, staff=staff, card_number=serial,
                                           valid_until=valid_until, issued_on=issued_on, token=token,
                                           sample=False)
    return _with_notes(_create_once(
        request_key,
        serial=serial,
        verification_token=token,
        rendered_svg=front,
        rendered_svg_back=back,
        artwork_sha256=_sha256(front, back) if front else "",
        kind=DocumentKind.ID_CARD,
        learner=learner,
        staff=staff,
        id_card_template=template,
        issued_on=issued_on,
        issued_by=user,
        rendered_body=card_body,
        rendered_design={"header_colour": template.header_colour, "template_name": template.name,
                         **_design_record(template)},
        valid_until=valid_until,
        note=note,
        created_by=user,
        updated_by=user,
    ), notes)


def _card_body(template, *, learner=None, staff=None, issued_on) -> str:
    """The card's text record: its title and each chosen field, as issued."""
    if learner is not None:
        values = _learner_values(learner, issued_on=issued_on, serial="")
        values.update(phone=learner.phone, blood_group=learner.blood_group)
    else:
        values = _staff_values(staff, issued_on=issued_on, serial="")
        values.update(
            phone=staff.contact_no, address=staff.local_address,
            dob=staff.date_of_birth.isoformat() if staff.date_of_birth else "",
        )
    # Freeze the selected information at issue time. A later edit to the
    # person or template must not silently rewrite the card that was issued.
    shown = [f for f in template.visible_fields if f in ID_CARD_FIELDS]
    if template.design or template.layout_version_id:
        # BR-CRT-011 and BR-CRT-024: a designed card never prints private details.
        shown = [f for f in shown if f not in ID_CARD_PRIVATE_FIELDS]
    return "\n".join(
        [template.title or template.name]
        + [f"{ID_CARD_FIELDS[field]}: {values.get(field) or '—'}" for field in shown]
    )


def _card_artwork(template, *, learner=None, staff=None, card_number, valid_until, issued_on,
                  token="", sample=True):
    """Draw the card for one cardholder. Returns (front, back, notes)."""
    from apps.certificates.designs.render import photo_data_uri

    person = learner if learner is not None else staff
    drawn = render_id_card_artwork(
        template=template,
        cardholder_name=person.full_name,
        role_detail=_role_detail(learner=learner, staff=staff),
        card_number=card_number,
        valid_until=valid_until,
        photo=None if template.layout_version_id else photo_data_uri(person.photo),
        photo_field=person.photo,
        id_number=learner.admission_no if learner is not None else (staff.employee_id or ""),
        issued_on=issued_on,
        token=token,
        sample=sample,
    )
    notes = notes_for(drawn)
    if sample and not template.layout_version_id and not person.photo:
        # The pack renderer warns only when issuing; the issuer's preview should say so too.
        notes = pack_notes(["no_photo"]) + notes
    return drawn.front, drawn.back, notes


def preview_id_card(*, template, learner=None, staff=None) -> dict:
    """
    BR-CRT-026. What a card would look like for one cardholder, marked SAMPLE,
    with anything the issuer should know (such as a missing photo). Nothing
    is issued or numbered.
    """
    from dateutil.relativedelta import relativedelta

    if (learner is None) == (staff is None):
        raise CertificateError("one_recipient", "Choose a learner or a staff member to preview.")
    if template.audience == Audience.LEARNER and learner is None:
        raise CertificateError("learner_required", f"{template.name} is a learner template.")
    if template.audience == Audience.STAFF and staff is None:
        raise CertificateError("staff_required", f"{template.name} is a staff template.")
    today = timezone.localdate()
    result = {"body": _card_body(template, learner=learner, staff=staff, issued_on=today)}
    if template.design or template.layout_version_id:
        front, back, notes = _card_artwork(
            template, learner=learner, staff=staff, card_number="SAMPLE",
            valid_until=today + relativedelta(months=template.valid_months), issued_on=today,
        )
        record = _design_record(template)
        if template.layout_version_id:
            width, height = record["width_mm"], record["height_mm"]
        else:
            from apps.certificates.designs import ID_CARD_DESIGNS

            design = ID_CARD_DESIGNS[template.design]
            width, height = design.width_mm, design.height_mm
        result.update(front=front, back=back, width_mm=width, height_mm=height, notes=notes)
    return result


def _design_record(template) -> dict:
    """Which pack design (or editor layout version) a document was drawn from."""
    version = getattr(template, "layout_version", None)
    if version is not None:
        from apps.certificates.layouts import PAGES

        page = PAGES[version.page]
        from apps.certificates.models import Signatory
        from apps.certificates.services.layout_service import signatory_ids

        record = {"layout": version.layout.name, "layout_id": version.layout_id,
                  "layout_version": version.number, "engine_revision": version.engine_revision,
                  "page": version.page, "width_mm": page.width_mm, "height_mm": page.height_mm,
                  # Who signed, as they were named at issue (the images are in the artwork).
                  "signatories": [{"id": s.pk, "name": s.name, "title": s.title}
                                  for s in Signatory.objects.filter(pk__in=signatory_ids(version.as_layout()))]}
        if getattr(template, "design_title", ""):
            record["design_title"] = template.design_title
        return record
    if not template.design:
        return {}
    from apps.certificates.designs import ARTWORK_REVISION

    record = {"design": template.design, "artwork_revision": ARTWORK_REVISION}
    if getattr(template, "design_title", ""):
        record["design_title"] = template.design_title
    return record


def _with_notes(document: IssuedDocument, notes: list[str]) -> IssuedDocument:
    """
    Carry what the issuer should know (a missing photo, an empty school
    contact) back with the new document. Not stored: the artwork is the record.
    """
    document.issue_notes = list(notes)
    return document


def _create_once(request_key, **fields) -> IssuedDocument:
    """
    Create the document. With a request key, a concurrent duplicate request
    that lost the race gets the winner's document instead of an error.
    """
    if not request_key:
        return IssuedDocument.objects.create(**fields)
    try:
        with transaction.atomic():
            return IssuedDocument.objects.create(request_key=request_key, **fields)
    except IntegrityError:
        existing = _existing_for_key(request_key)
        if existing is None:
            raise
        return existing


@transaction.atomic
def issue_batch(*, template, learners, kind, issued_on=None, user=None):
    """
    Issue to a list of learners, reporting what it could not do.

    Legacy's `generatemultiple()` took a JSON array of ids from POST, produced
    the documents and recorded none of them — and had no permission check.
    """
    from apps.certificates.services.template_lifecycle import require_issuable

    require_issuable(template)  # one refusal, not one skip per learner
    issuer = issue_certificate if kind == DocumentKind.CERTIFICATE else issue_id_card

    issued = []
    skipped = []
    warnings = []
    for learner in learners:
        try:
            issued.append(
                issuer(
                    template=template, learner=learner, issued_on=issued_on, user=user
                )
            )
        except CertificateError as exc:
            skipped.append(
                {
                    "learner": learner.full_name,
                    "code": exc.code,
                    "reason": exc.message,
                }
            )
            continue
        notes = getattr(issued[-1], "issue_notes", [])
        if notes:
            # Issued, but someone should look: a missing photo, an empty field.
            warnings.append({"learner": learner.full_name, "serial": issued[-1].serial, "notes": notes})
    return {"issued": len(issued), "serials": [d.serial for d in issued],
            "documents": [d.pk for d in issued], "skipped": skipped, "warnings": warnings}


@transaction.atomic
def revoke(*, document, reason, revoked_on=None, user=None) -> IssuedDocument:
    """
    BR-CRT-004. A document issued in error is revoked, and says why.

    ★ Not deleted. Legacy had nothing to delete — it never recorded the issue —
    but `Studentidcard::delete($id)` did remove a template outright, with no
    permission check.
    """
    if document.revoked_on is not None:
        raise CertificateError(
            "already_revoked", f"{document.serial} was revoked on {document.revoked_on}."
        )
    if not reason.strip():
        raise CertificateError("reason_required", "Say why it is being revoked.")

    revoked_on = revoked_on or timezone.localdate()
    if revoked_on < document.issued_on:
        raise CertificateError(
            "revoked_before_issued",
            f"{document.serial} was issued on {document.issued_on}.",
        )

    document.revoked_on = revoked_on
    document.revoked_reason = reason.strip()
    document.updated_by = user
    document.save(
        update_fields=["revoked_on", "revoked_reason", "updated_by", "updated_at"]
    )
    return document


# ------------------------------------------------------------------- reports


def issue_register(*, kind=None, date_from=None, date_to=None, learner=None,
                   valid_only=False):
    """
    ★ What has been issued — the register legacy had no way to produce.
    """
    documents = IssuedDocument.objects.select_related(
        "learner", "staff", "certificate_template", "id_card_template", "issued_by"
    )
    if kind:
        documents = documents.filter(kind=kind)
    if learner is not None:
        documents = documents.filter(learner=learner)
    if date_from:
        documents = documents.filter(issued_on__gte=date_from)
    if date_to:
        documents = documents.filter(issued_on__lte=date_to)

    rows = []
    for document in documents.order_by("-issued_on", "-id"):
        if valid_only and not document.is_valid:
            continue
        template = document.certificate_template or document.id_card_template
        rows.append(
            {
                "document": document.pk,
                "serial": document.serial,
                "kind": document.kind,
                "kind_display": document.get_kind_display(),
                "recipient": document.recipient_name,
                "admission_no": (
                    document.learner.admission_no if document.learner_id else ""
                ),
                "template": template.name if template else "",
                "issued_on": document.issued_on,
                "issued_by": (
                    document.issued_by.get_username() if document.issued_by_id else ""
                ),
                "valid_until": document.valid_until,
                "is_valid": document.is_valid,
                "revoked_on": document.revoked_on,
            }
        )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "rows": rows,
        "total": len(rows),
    }


def expiring_cards(*, within_days=30):
    """
    ID cards about to lapse.

    Legacy had no expiry, so this question could not be asked.
    """
    from datetime import timedelta

    today = timezone.localdate()
    cutoff = today + timedelta(days=within_days)

    documents = (
        IssuedDocument.objects.filter(
            kind=DocumentKind.ID_CARD,
            revoked_on__isnull=True,
            valid_until__isnull=False,
            valid_until__lte=cutoff,
        )
        .select_related("learner", "staff", "id_card_template")
        .order_by("valid_until")
    )

    return {
        "as_of": today,
        "within_days": within_days,
        "rows": [
            {
                "document": document.pk,
                "serial": document.serial,
                "recipient": document.recipient_name,
                "admission_no": (
                    document.learner.admission_no if document.learner_id else ""
                ),
                "template": (
                    document.id_card_template.name
                    if document.id_card_template_id
                    else ""
                ),
                "valid_until": document.valid_until,
                "days_left": (document.valid_until - today).days,
                "has_lapsed": document.valid_until < today,
            }
            for document in documents
        ],
        "total": documents.count(),
    }


def learner_documents(*, learner):
    """
    Every document a learner has been given.

    ★ Impossible in legacy: nothing recorded an issue at all.
    """
    return {
        "learner": {"id": learner.pk, "name": learner.full_name},
        "rows": [
            {
                "document": document.pk,
                "serial": document.serial,
                "kind": document.kind,
                "kind_display": document.get_kind_display(),
                "template": (
                    document.certificate_template.name
                    if document.certificate_template_id
                    else (
                        document.id_card_template.name
                        if document.id_card_template_id
                        else ""
                    )
                ),
                "issued_on": document.issued_on,
                "valid_until": document.valid_until,
                "is_valid": document.is_valid,
                "revoked_on": document.revoked_on,
                "revoked_reason": document.revoked_reason,
            }
            for document in IssuedDocument.objects.filter(learner=learner)
            .select_related("certificate_template", "id_card_template")
            .order_by("issued_on", "id")
        ],
    }


# ------------------------------------------------------------------ samples


SAMPLE_RECIPIENT = "Sample Recipient"


def sample_certificate(design_key, *, title="", wording=""):
    """A catalogue preview. Clearly marked SAMPLE; nothing is issued."""
    from apps.certificates.designs import CERTIFICATE_DESIGNS
    from apps.certificates.designs.render import DesignError, render_certificate

    design = CERTIFICATE_DESIGNS[design_key]
    school, _ = _school_bits()
    try:
        return render_certificate(
            design, school_name=school.name, school_motto=school.motto,
            title=title or design.title, recipient_name=SAMPLE_RECIPIENT,
            wording=wording or design.default_wording,
            award_date_label=f"Awarded on {_display_date(timezone.localdate())}",
            sample=True,
        )
    except DesignError as exc:
        raise _design_error(exc) from exc


def sample_id_card(design_key):
    from apps.certificates.designs import ID_CARD_DESIGNS
    from apps.certificates.designs.render import DesignError, render_id_card

    design = ID_CARD_DESIGNS[design_key]
    school, contact = _school_bits()
    common = dict(
        school_name=school.name, school_contact=contact,
        cardholder_name=SAMPLE_RECIPIENT,
        role_detail="Form 1 A" if design.audience == "learner" else "Teacher · Sciences",
        card_number="SAMPLE", validity_label="—", sample=True,
    )
    try:
        return (render_id_card(design, side="front", **common).svg,
                render_id_card(design, side="back", **common).svg)
    except DesignError as exc:
        raise _design_error(exc) from exc


def public_verification(token: str):
    """
    BR-CRT-008. What anyone holding the document may learn from its code:
    whether it is genuine, nothing about the person beyond initials.
    Returns None for a token that matches nothing.
    """
    from apps.schoolsettings.models import School

    if not token or len(token) > 32:
        return None
    doc = (
        IssuedDocument.objects.select_related(
            "learner", "staff", "certificate_template", "id_card_template")
        .filter(verification_token=token).first()
    )
    if doc is None:
        return None
    today = timezone.localdate()
    # Same rule as IssuedDocument.is_valid: any recorded revocation stands.
    if doc.revoked_on is not None:
        state = "revoked"
    elif doc.valid_until and doc.valid_until < today:
        state = "expired"
    else:
        state = "valid"
    if doc.certificate_template_id:
        from apps.certificates.designs import CERTIFICATE_DESIGNS

        design = (doc.rendered_design or {}).get("design") or ""
        title = (
            (doc.rendered_design or {}).get("design_title")
            or (CERTIFICATE_DESIGNS[design].title if design in CERTIFICATE_DESIGNS else "")
            or doc.certificate_template.name
        )
    else:
        title = "Student ID card" if doc.learner_id else "Staff ID card"
    name = doc.recipient_name or ""
    initials = "".join(part[0].upper() + "." for part in name.split() if part[:1].isalpha())
    return {
        "status": state,
        "kind": doc.kind,
        "title": title,
        "serial": doc.serial,
        "issued_on": doc.issued_on.isoformat(),
        "valid_until": doc.valid_until.isoformat() if doc.valid_until else None,
        "revoked_on": doc.revoked_on.isoformat() if state == "revoked" else None,
        "holder_initials": initials,
        "school": School.load().name,
    }
