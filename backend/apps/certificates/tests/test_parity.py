"""
Functional parity — Certificates.

Two defining defects: producing a document was unguarded and took the learner id
off the URL, and nothing anywhere recorded that a document had been issued.
"""

from datetime import date

import pytest
from django.db import connection
from django.urls import reverse

from apps.certificates.models import (
    ID_CARD_FIELDS,
    CertificateTemplate,
    IdCardTemplate,
    IssuedDocument,
)
from apps.certificates.services import issuing_service
from apps.certificates.services.issuing_service import CertificateError

pytestmark = pytest.mark.django_db


# ------------------------------------------------------ ★ generating is gated


def test_parity_producing_a_document_is_gated(
    teacher_client, admin_client, transfer_template, tapiwa
):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    The two generation controllers had one permission check between them across
    eleven methods:

        admin/Generatecertificate.php   1 check / 6 methods
        admin/Generateidcard.php        1 check / 5 methods

    Only `index()` was checked. `search()`, `generate()`, `generatemultiple()`
    and `generatemultipledd()` all ran ungated.
    """
    assert teacher_client.post(
        reverse("v1:certificates:issued-certificate"),
        {"template": transfer_template.pk, "learner": tapiwa.pk},
        format="json",
    ).status_code == 403

    assert admin_client.post(
        reverse("v1:certificates:issued-certificate"),
        {"template": transfer_template.pk, "learner": tapiwa.pk},
        format="json",
    ).status_code == 201


def test_parity_the_learner_is_not_taken_off_the_url(admin_client, transfer_template):
    """
    ★ **Deprecate** MKS.

        public function generate($student, $class, $certificate) {
            $resultlist = $this->student_model->searchByClassStudent($class, $student);
            $this->load->view('admin/certificate/transfercertificate', $data);
        }

    The learner id came straight off the URL, with no permission check and no
    ownership test — any authenticated admin-area user could produce a transfer
    certificate for any learner by walking ids.

    Issuing is a POST with a body, behind `certificates.issue`, and a learner
    that does not exist is refused rather than rendered blank.
    """
    r = admin_client.post(
        reverse("v1:certificates:issued-certificate"),
        {"template": transfer_template.pk, "learner": 999999},
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "not_found"
    assert not IssuedDocument.objects.exists()


def test_parity_designing_is_gated(teacher_client, admin_client):
    """
    ★ **Deprecate** MKS. `design_certificate` is absent from the database
    because **both its checks were commented out**:

        // if(!$this->rbac->hasPrivilege('design_certificate','can_view')){
        //      access_denied();
        //      }

    This is the same "code not in the DB" symptom as Discipline with the
    opposite consequence: there, live checks named absent codes and denied
    everyone; here the checks were disabled, so those paths ran with no gate.
    """
    assert teacher_client.get(
        reverse("v1:certificates:design-list")
    ).status_code == 403
    assert admin_client.get(reverse("v1:certificates:design-list")).status_code == 200


def test_parity_deleting_a_design_is_gated(teacher_client, learner_card):
    """
    **Deprecate** MKS. `Studentidcard::delete($id)` had no permission check,
    though `Certificate::delete($id)` did.
    """
    assert teacher_client.delete(
        reverse("v1:certificates:id-card-design-detail", args=[learner_card.pk])
    ).status_code == 403


# ------------------------------------------------------ ★ the issue record


def test_parity_an_issue_is_recorded(transfer_template, tapiwa, tapiwa_enrolment):
    """
    ★ **Improve** MKS — the second defect this module exists to fix.

    `certificates` and `id_card` held **templates**. There is no table anywhere
    in the dump that records a document having been produced for a learner: not
    when, not by whom, not from which template. A school could not answer "did
    we ever issue this child a transfer certificate?"
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_name = 'certificates_issueddocument'
            """
        )
        assert cursor.fetchone()[0] == 1

    document = issuing_service.issue_certificate(
        template=transfer_template, learner=tapiwa, issued_on=date(2026, 3, 1)
    )
    assert document.serial
    assert document.issued_on == date(2026, 3, 1)
    assert document.certificate_template_id == transfer_template.pk


def test_parity_the_wording_is_frozen_at_issue(issued_certificate, transfer_template):
    """
    ★ **Improve** MKS. Legacy re-rendered from the current template every time,
    so editing the wording silently restated what had already been handed over —
    if anyone could have found it, which they could not.
    """
    original = issued_certificate.rendered_body

    issuing_service.save_certificate_template(
        template=transfer_template, body="Entirely new wording for [name]."
    )
    issued_certificate.refresh_from_db()
    assert issued_certificate.rendered_body == original


def test_parity_a_document_is_revoked_not_deleted(admin_client, issued_certificate):
    issuing_service.revoke(document=issued_certificate, reason="Issued in error")
    issued_certificate.refresh_from_db()

    assert issued_certificate.revoked_on is not None
    assert not issued_certificate.is_valid
    assert IssuedDocument.objects.filter(pk=issued_certificate.pk).exists()

    assert admin_client.delete(
        reverse("v1:certificates:issued-detail", args=[issued_certificate.pk])
    ).status_code == 405


# ---------------------------------------------------------------- ★ tokens


def test_parity_an_unknown_placeholder_is_caught(db, seeded):
    """
    ★ **Improve** MKS. The sample certificate body is full of `[name]`, `[dob]`,
    `[present_address]` tokens, and nothing validated them — an unknown token
    was printed **literally** onto the document handed to the recipient.
    """
    with pytest.raises(CertificateError) as exc:
        issuing_service.save_certificate_template(
            name="Typo", audience="learner", body="Awarded to [nmae] of [addres]."
        )
    assert exc.value.code == "unknown_tokens"
    assert "[nmae]" in exc.value.message
    assert "[addres]" in exc.value.message


def test_parity_every_token_resolves(transfer_template, tapiwa, tapiwa_enrolment):
    body = issuing_service.render(
        template=transfer_template, learner=tapiwa, serial="CERT000001"
    )
    assert "[" not in body


# ------------------------------------------------------------------- schema


def test_parity_the_id_card_fields_are_a_set_not_columns():
    """
    ★ **Deprecate** MKS. `id_card` carried **nine `enable_* tinyint(1)`
    columns** — `enable_admission_no`, `enable_student_name`, `enable_class`,
    `enable_fathers_name`, `enable_mothers_name`, `enable_address`,
    `enable_phone`, `enable_dob`, `enable_blood_group` — so printing one more
    thing required a schema migration.
    """
    field_names = {f.name for f in IdCardTemplate._meta.get_fields()}
    for legacy in (
        "enable_admission_no",
        "enable_student_name",
        "enable_class",
        "enable_dob",
        "enable_blood_group",
    ):
        assert legacy not in field_names

    assert "visible_fields" in field_names
    assert "blood_group" in ID_CARD_FIELDS


def test_parity_the_school_is_not_copied_onto_the_template(learner_card, tapiwa):
    """
    ★ **Deprecate** MKS. `id_card.school_name varchar(100)` and
    `.school_address varchar(500)` duplicated the school profile onto every
    template, so renaming the school left old cards wrong.
    """
    field_names = {f.name for f in IdCardTemplate._meta.get_fields()}
    assert "school_name" not in field_names
    assert "school_address" not in field_names


def test_parity_the_audience_is_a_choice_not_a_tinyint():
    """
    **Deprecate** MKS. `certificates.created_for tinyint(1)
    COMMENT '1 = staff, 2 = students'` — MySQL's boolean type holding a
    two-valued enum, with the meaning living in a SQL comment the application
    never reads.
    """
    field = CertificateTemplate._meta.get_field("audience")
    assert field.choices
    assert {c[0] for c in field.choices} == {"learner", "staff"}


def test_parity_timestamps_are_timestamps():
    """
    **Deprecate** MKS. `certificates.created_at varchar(100)` **and**
    `updated_at varchar(100)` — both dates as text. `id_card` had no timestamps
    at all.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'certificates_%'
            AND column_name IN ('created_at', 'updated_at', 'issued_on',
                                'valid_until', 'revoked_on')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        expected = (
            "timestamp with time zone"
            if column in ("created_at", "updated_at")
            else "date"
        )
        assert data_type == expected, f"{table}.{column} is {data_type}"


def test_parity_the_layout_units_are_named():
    """
    **Improve** MKS. `header_height`, `content_height`, `footer_height`,
    `content_width` and `enable_image_height` were unitless `int(11)`s.
    """
    field_names = {f.name for f in CertificateTemplate._meta.get_fields()}
    for named in (
        "header_height_mm",
        "content_height_mm",
        "footer_height_mm",
        "content_width_mm",
        "photo_height_mm",
    ):
        assert named in field_names


def test_parity_an_id_card_has_an_expiry(issued_card):
    """
    ★ **Improve** MKS. There was no expiry anywhere, so a card printed in
    Grade 1 was as valid as one printed yesterday.
    """
    assert issued_card.valid_until is not None
    assert issued_card.valid_until > issued_card.issued_on


def test_parity_a_document_has_one_recipient(transfer_template, tapiwa, teacher_profile):
    """
    **Improve** MKS. `created_for` said whether a *template* was for staff or
    learners; nothing tied a produced document to anyone at all.
    """
    with pytest.raises(CertificateError):
        issuing_service.issue_certificate(
            template=transfer_template, learner=tapiwa, staff=teacher_profile
        )
