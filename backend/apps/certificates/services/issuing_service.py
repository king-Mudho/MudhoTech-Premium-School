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
"""

from __future__ import annotations

import re

from django.db import transaction
from django.utils import timezone

from apps.certificates.models import (
    ID_CARD_FIELDS,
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

    if template is None:
        return CertificateTemplate.objects.create(
            audience=audience, body=body, **fields
        )

    template.audience = audience
    template.body = body
    for key, value in fields.items():
        setattr(template, key, value)
    template.save()
    return template


@transaction.atomic
def save_id_card_template(*, template=None, visible_fields=None, **fields):
    """
    BR-CRT-006. Which fields to print is a validated set.

    ★ Legacy froze this into nine `enable_* tinyint(1)` columns, so printing one
    more thing required a schema migration.
    """
    if visible_fields is not None:
        bad = sorted(set(visible_fields) - set(ID_CARD_FIELDS))
        if bad:
            raise CertificateError(
                "unknown_fields",
                f"An ID card cannot print: {', '.join(bad)}. "
                f"Available: {', '.join(sorted(ID_CARD_FIELDS))}.",
            )
        fields["visible_fields"] = list(visible_fields)

    if template is None:
        return IdCardTemplate.objects.create(**fields)

    for key, value in fields.items():
        setattr(template, key, value)
    template.save()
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


# ------------------------------------------------------------------- issuing


@transaction.atomic
def issue_certificate(
    *, template, learner=None, staff=None, issued_on=None, note="", user=None
) -> IssuedDocument:
    """
    ★ BR-CRT-002/003. Produce a certificate **and record that it was produced**.

    Legacy's `generate($student, $class, $certificate)` rendered a view from a
    learner id taken off the URL, with no permission check, and wrote nothing
    down. Nobody could later say a certificate had been issued at all.
    """
    from apps.schoolsettings.services import numbering_service

    if not template.is_active:
        raise CertificateError(
            "template_inactive", f"{template.name} is no longer in use."
        )
    if (learner is None) == (staff is None):
        raise CertificateError(
            "one_recipient",
            "A document is issued to a learner or to a staff member.",
        )

    issued_on = issued_on or timezone.localdate()
    serial = numbering_service.allocate("certificate")

    return IssuedDocument.objects.create(
        serial=serial,
        kind=DocumentKind.CERTIFICATE,
        learner=learner,
        staff=staff,
        certificate_template=template,
        issued_on=issued_on,
        issued_by=user,
        rendered_body=render(
            template=template,
            learner=learner,
            staff=staff,
            issued_on=issued_on,
            serial=serial,
        ),
        rendered_design={"template_name": template.name,
                         "center_header": template.center_header,
                         "center_footer": template.center_footer},
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def issue_id_card(
    *, template, learner=None, staff=None, issued_on=None, note="", user=None
) -> IssuedDocument:
    """
    BR-CRT-005. An ID card expires; a certificate does not.

    Legacy had no notion of expiry, so a card printed in Grade 1 was as valid as
    one printed yesterday.
    """
    from dateutil.relativedelta import relativedelta

    from apps.schoolsettings.services import numbering_service

    if not template.is_active:
        raise CertificateError(
            "template_inactive", f"{template.name} is no longer in use."
        )
    if (learner is None) == (staff is None):
        raise CertificateError(
            "one_recipient",
            "A document is issued to a learner or to a staff member.",
        )
    if template.audience == Audience.LEARNER and learner is None:
        raise CertificateError("learner_required", f"{template.name} is a learner template.")
    if template.audience == Audience.STAFF and staff is None:
        raise CertificateError("staff_required", f"{template.name} is a staff template.")

    issued_on = issued_on or timezone.localdate()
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
    card_body = "\n".join(
        [template.title or template.name]
        + [f"{ID_CARD_FIELDS[field]}: {values.get(field) or '—'}"
           for field in template.visible_fields if field in ID_CARD_FIELDS]
    )
    return IssuedDocument.objects.create(
        serial=numbering_service.allocate("id_card"),
        kind=DocumentKind.ID_CARD,
        learner=learner,
        staff=staff,
        id_card_template=template,
        issued_on=issued_on,
        issued_by=user,
        rendered_body=card_body,
        rendered_design={"header_colour": template.header_colour, "template_name": template.name},
        valid_until=issued_on + relativedelta(months=template.valid_months),
        note=note,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def issue_batch(*, template, learners, kind, issued_on=None, user=None):
    """
    Issue to a list of learners, reporting what it could not do.

    Legacy's `generatemultiple()` took a JSON array of ids from POST, produced
    the documents and recorded none of them — and had no permission check.
    """
    issuer = issue_certificate if kind == DocumentKind.CERTIFICATE else issue_id_card

    issued = []
    skipped = []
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
    return {"issued": len(issued), "serials": [d.serial for d in issued], "skipped": skipped}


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
