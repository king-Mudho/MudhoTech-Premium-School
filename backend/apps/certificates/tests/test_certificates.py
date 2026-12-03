"""
Templates, rendering, and the record of what was issued.

Legacy produced documents from four unguarded methods, took the learner id off
the URL, and recorded nothing about what had been handed over.
"""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.certificates.models import (
    Audience,
    CertificateTemplate,
    DocumentKind,
    IssuedDocument,
)
from apps.certificates.services import issuing_service
from apps.certificates.services.issuing_service import CertificateError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------ ★ the tokens


def test_an_unknown_placeholder_is_refused(db, seeded):
    """
    ★ BR-CRT-001. Legacy accepted any `[token]` and printed unknown ones
    **literally**, so a typo reached the recipient as `[addres]`.
    """
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(
            name="Broken", audience=Audience.LEARNER,
            body="Awarded to [name] of [addres].",
        )
    assert exc.value.code == "unknown_tokens"
    assert "[addres]" in exc.value.message


def test_a_staff_token_is_unknown_on_a_learner_template(db, seeded):
    """The registry is per audience — a learner has no `designation`."""
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(
            name="Wrong audience", audience=Audience.LEARNER,
            body="[name] is our [designation].",
        )
    assert exc.value.code == "unknown_tokens"


def test_a_valid_template_saves(db, seeded):
    template = issuing_service.save_certificate_template(
        name="Good", audience=Audience.LEARNER, body="Awarded to [name]."
    )
    assert template.pk is not None


def test_editing_into_an_unknown_token_is_refused(transfer_template):
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(
            template=transfer_template, body="Awarded to [nmae]."
        )
    assert exc.value.code == "unknown_tokens"


# ---------------------------------------------------------------- rendering


def test_the_tokens_resolve(transfer_template, tapiwa, tapiwa_enrolment, grade4):
    body = issuing_service.render(
        template=transfer_template,
        learner=tapiwa,
        issued_on=date(2026, 3, 1),
        serial="CERT000001",
    )

    assert "Tapiwa Ncube" in body
    assert "ADM01101" in body
    assert "2014-05-20" in body
    assert str(grade4) in body
    assert "2026-03-01" in body
    assert "CERT000001" in body
    assert "[" not in body, "every placeholder was resolved"


def test_the_school_name_comes_from_the_profile(transfer_template, tapiwa):
    """
    ★ Legacy duplicated `school_name` onto every ID-card template, so renaming
    the school left old ones wrong.
    """
    from apps.schoolsettings.models import School

    school = School.load()
    school.name = "Renamed Academy"
    school.save(update_fields=["name"])

    body = issuing_service.render(template=transfer_template, learner=tapiwa)
    assert "Renamed Academy" in body


def test_a_learner_template_needs_a_learner(transfer_template, teacher_profile):
    with pytest.raises(CertificateError) as exc:
        issuing_service.render(template=transfer_template, staff=teacher_profile)
    assert exc.value.code == "learner_required"


def test_a_staff_template_needs_a_staff_member(staff_template, tapiwa):
    with pytest.raises(CertificateError) as exc:
        issuing_service.render(template=staff_template, learner=tapiwa)
    assert exc.value.code == "staff_required"


def test_a_staff_certificate_renders(staff_template, teacher_profile):
    body = issuing_service.render(
        template=staff_template, staff=teacher_profile, serial="CERT000002"
    )
    assert "Chipo Dube" in body
    assert teacher_profile.employee_id in body


# ------------------------------------------------------------ ★ the record


def test_issuing_records_what_was_issued(transfer_template, tapiwa, tapiwa_enrolment):
    """
    ★ **The defect this module exists to fix.**

    `certificates` and `id_card` held templates. **Nothing anywhere** recorded
    that a document had been produced — not when, not by whom, not from which
    template. A school could not answer "did we ever issue this child a transfer
    certificate?"
    """
    assert IssuedDocument.objects.count() == 0

    document = issuing_service.issue_certificate(
        template=transfer_template, learner=tapiwa, issued_on=date(2026, 3, 1)
    )

    assert document.serial.startswith("CERT")
    assert document.kind == DocumentKind.CERTIFICATE
    assert document.learner_id == tapiwa.pk
    assert document.certificate_template_id == transfer_template.pk
    assert document.issued_on == date(2026, 3, 1)
    assert IssuedDocument.objects.count() == 1


def test_the_rendered_text_is_kept(issued_certificate, transfer_template):
    """
    ★ BR-CRT-003. Editing the template afterwards cannot restate what was
    handed over.
    """
    original = issued_certificate.rendered_body
    assert "Tapiwa Ncube" in original

    issuing_service.save_certificate_template(
        template=transfer_template, body="Completely different wording for [name]."
    )
    issued_certificate.refresh_from_db()

    assert issued_certificate.rendered_body == original


def test_certificate_heading_and_footer_are_frozen_on_issue(transfer_template, tapiwa):
    transfer_template.center_header = "Test school heading"
    transfer_template.center_footer = "Presented by the school"
    transfer_template.save(update_fields=["center_header", "center_footer"])
    document = issuing_service.issue_certificate(template=transfer_template, learner=tapiwa)
    transfer_template.center_header = "Changed later"
    transfer_template.center_footer = "Changed later"
    transfer_template.save(update_fields=["center_header", "center_footer"])
    document.refresh_from_db()
    assert document.rendered_design["center_header"] == "Test school heading"
    assert document.rendered_design["center_footer"] == "Presented by the school"


def test_a_document_has_exactly_one_recipient(transfer_template, tapiwa, teacher_profile):
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(
            template=transfer_template, learner=tapiwa, staff=teacher_profile
        )
    assert exc.value.code == "one_recipient"

    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=transfer_template)
    assert exc.value.code == "one_recipient"


def test_a_retired_design_issues_nothing(transfer_template, tapiwa):
    transfer_template.is_active = False
    transfer_template.save(update_fields=["is_active"])
    with pytest.raises(CertificateError) as exc:
        issuing_service.issue_certificate(template=transfer_template, learner=tapiwa)
    assert exc.value.code == "template_inactive"


def test_each_issue_gets_its_own_serial(transfer_template, tapiwa, rudo):
    first = issuing_service.issue_certificate(
        template=transfer_template, learner=tapiwa
    )
    second = issuing_service.issue_certificate(
        template=transfer_template, learner=rudo
    )
    assert first.serial != second.serial


# ----------------------------------------------------------------- id cards


def test_an_id_card_expires(learner_card, tapiwa):
    """
    ★ BR-CRT-005. Legacy had no expiry at all, so a card printed in Grade 1 was
    as valid as one printed yesterday.
    """
    document = issuing_service.issue_id_card(
        template=learner_card, learner=tapiwa, issued_on=date(2026, 1, 15)
    )
    assert document.serial.startswith("IDC")
    assert document.valid_until == date(2027, 1, 15)
    assert document.is_valid


def test_a_lapsed_card_is_not_valid(learner_card, tapiwa):
    document = issuing_service.issue_id_card(
        template=learner_card,
        learner=tapiwa,
        issued_on=timezone.localdate() - timedelta(days=400),
    )
    assert not document.is_valid


def test_a_certificate_does_not_expire(issued_certificate):
    assert issued_certificate.valid_until is None
    assert issued_certificate.is_valid


def test_an_id_card_prints_only_chosen_fields(db, seeded):
    """
    ★ BR-CRT-006. Legacy froze this into nine `enable_* tinyint(1)` columns, so
    printing one more thing required a schema migration.
    """
    template = issuing_service.save_id_card_template(
        name="Minimal", visible_fields=["name", "admission_no"]
    )
    assert template.visible_fields == ["name", "admission_no"]


def test_an_unknown_id_card_field_is_refused(db, seeded):
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_id_card_template(
            name="Bad", visible_fields=["name", "shoe_size"]
        )
    assert exc.value.code == "unknown_fields"


# ------------------------------------------------------------------ revoking


def test_revoking_says_why(issued_certificate):
    """
    ★ BR-CRT-004. Not deleted. Legacy had nothing to delete — it never recorded
    the issue — but `Studentidcard::delete($id)` removed a template outright,
    with no permission check.
    """
    issuing_service.revoke(
        document=issued_certificate,
        reason="Issued against the wrong learner.",
        revoked_on=date(2026, 3, 5),
    )
    issued_certificate.refresh_from_db()

    assert issued_certificate.revoked_on == date(2026, 3, 5)
    assert issued_certificate.revoked_reason == "Issued against the wrong learner."
    assert not issued_certificate.is_valid
    assert IssuedDocument.objects.filter(pk=issued_certificate.pk).exists()


def test_revoking_needs_a_reason(issued_certificate):
    with pytest.raises(CertificateError) as exc:
        issuing_service.revoke(document=issued_certificate, reason="  ")
    assert exc.value.code == "reason_required"


def test_a_document_cannot_be_revoked_twice(issued_certificate):
    issuing_service.revoke(document=issued_certificate, reason="Error")
    with pytest.raises(CertificateError) as exc:
        issuing_service.revoke(document=issued_certificate, reason="Again")
    assert exc.value.code == "already_revoked"


def test_revoking_before_issuing_is_refused(issued_certificate):
    with pytest.raises(CertificateError) as exc:
        issuing_service.revoke(
            document=issued_certificate, reason="x", revoked_on=date(2026, 1, 1)
        )
    assert exc.value.code == "revoked_before_issued"


# ------------------------------------------------------------------- batches


def test_a_batch_issues_to_each_learner(transfer_template, tapiwa, rudo):
    result = issuing_service.issue_batch(
        template=transfer_template,
        learners=[tapiwa, rudo],
        kind=DocumentKind.CERTIFICATE,
    )
    assert result["issued"] == 2
    assert len(set(result["serials"])) == 2
    assert result["skipped"] == []


def test_a_batch_reports_what_it_skipped(staff_template, tapiwa, rudo):
    """A learner cannot be given a staff certificate."""
    result = issuing_service.issue_batch(
        template=staff_template,
        learners=[tapiwa, rudo],
        kind=DocumentKind.CERTIFICATE,
    )
    assert result["issued"] == 0
    assert len(result["skipped"]) == 2
    assert result["skipped"][0]["code"] == "staff_required"


# ------------------------------------------------------------------ reports


def test_the_issue_register(issued_certificate, issued_card):
    result = issuing_service.issue_register()
    assert result["total"] == 2

    certificates = issuing_service.issue_register(kind=DocumentKind.CERTIFICATE)
    assert certificates["total"] == 1
    assert certificates["rows"][0]["serial"] == issued_certificate.serial


def test_the_register_can_show_only_valid_documents(issued_certificate, issued_card):
    issuing_service.revoke(document=issued_certificate, reason="Error")
    result = issuing_service.issue_register(valid_only=True)
    assert result["total"] == 1
    assert result["rows"][0]["serial"] == issued_card.serial


def test_expiring_cards(learner_card, tapiwa, rudo):
    """Legacy had no expiry, so this question could not be asked."""
    issuing_service.issue_id_card(
        template=learner_card,
        learner=tapiwa,
        issued_on=timezone.localdate() - timedelta(days=355),
    )
    issuing_service.issue_id_card(
        template=learner_card, learner=rudo, issued_on=timezone.localdate()
    )

    result = issuing_service.expiring_cards(within_days=30)
    assert result["total"] == 1
    assert result["rows"][0]["days_left"] == 10


def test_a_revoked_card_is_not_expiring(learner_card, tapiwa):
    document = issuing_service.issue_id_card(
        template=learner_card,
        learner=tapiwa,
        issued_on=timezone.localdate() - timedelta(days=355),
    )
    issuing_service.revoke(document=document, reason="Lost")
    assert issuing_service.expiring_cards(within_days=30)["total"] == 0


def test_a_learners_documents(issued_certificate, issued_card, tapiwa):
    """★ Impossible in legacy: nothing recorded an issue at all."""
    result = issuing_service.learner_documents(learner=tapiwa)
    assert len(result["rows"]) == 2
    assert {row["kind"] for row in result["rows"]} == {"certificate", "id_card"}


def test_a_learner_with_no_documents(rudo):
    assert issuing_service.learner_documents(learner=rudo)["rows"] == []
