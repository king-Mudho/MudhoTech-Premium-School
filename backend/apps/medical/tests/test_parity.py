"""
Functional parity — Medical.

Two defining defects: a delete button that deletes a department, and health
records gated on the Academics class-structure permission.
"""

from datetime import date

import pytest
from django.db import connection
from django.urls import reverse

from apps.medical.models import (
    AllergyType,
    MedicalAccessLog,
    MedicalAlert,
    MedicalPractitioner,
    MedicalRecord,
)
from apps.medical.services import medical_service
from apps.medical.services.medical_service import MedicalError

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------- ★ the delete bug


def test_parity_deleting_a_practitioner_does_not_delete_a_department(
    nurse_client, admin_client, db, seeded
):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    All three medical controllers do the same thing:

        function delete($id) {
            if (!$this->rbac->hasPrivilege('class', 'can_delete')) { access_denied(); }
            $this->departments_model->remove($id);
            redirect('medical');
        }

    `Departments_model::remove()` is `DELETE FROM fd_department WHERE id = $id`.
    So pressing delete on a practitioner, a medical detail **or** an allergy
    deletes a **department** by that id and leaves the medical row untouched.

    Each medical model has a correct `remove($id)` of its own. It is dead code,
    called by nothing.
    """
    from apps.staff.models import Department

    department = Department.objects.create(name="Science")
    practitioner = MedicalPractitioner.objects.create(name="Dr Test")

    r = nurse_client.delete(
        reverse("v1:medical:practitioner-detail", args=[practitioner.pk])
    )
    assert r.status_code == 204

    assert not MedicalPractitioner.objects.filter(pk=practitioner.pk).exists()
    assert Department.objects.filter(pk=department.pk).exists(), (
        "the department is untouched — legacy would have deleted it instead"
    )


def test_parity_withdrawing_an_allergy_does_not_delete_a_department(
    nurse_client, db, seeded
):
    """The same bug sat in `Allergies::delete()` and `Medical_details::delete()`."""
    from apps.staff.models import Department

    department = Department.objects.create(name="Humanities")
    allergy = AllergyType.objects.create(name="Shellfish")

    r = nurse_client.delete(reverse("v1:medical:allergy-detail", args=[allergy.pk]))
    assert r.status_code == 204

    assert not AllergyType.objects.filter(pk=allergy.pk).exists()
    assert Department.objects.filter(pk=department.pk).exists()


# ------------------------------------------------------ ★ the permissions


def test_parity_medical_has_its_own_permission_codes(cashier_client, nurse_client):
    """
    ★ **Deprecate** MKS. All **six** `hasPrivilege` calls across the three
    medical controllers name `class` — the Academics class-structure code — and
    only role 1 (Admin) holds `class` among the live roles (Blueprint §4.3,
    IMP-P0-01).
    """
    assert cashier_client.get(reverse("v1:medical:record-list")).status_code == 403
    assert nurse_client.get(reverse("v1:medical:record-list")).status_code == 200


def test_parity_writing_a_record_is_not_a_view_permission(teacher_client, rudo):
    """
    ★ **Deprecate** MKS. Creating a health record happened inside `index()`,
    gated on `class can_view` — so permission to *look at the class list* was
    enough to write a child's health record.
    """
    r = teacher_client.post(
        reverse("v1:medical:record-list"),
        {"learner": rudo.pk, "condition": "Invented"},
        format="json",
    )
    assert r.status_code == 403
    assert not MedicalRecord.objects.exists()


def test_parity_editing_is_gated(teacher_client, admin_client, peanut_alert):
    """
    ★ **Deprecate** MKS. `edit($id)` had **no permission check at all** in all
    three controllers — 6 checks across 12 methods.
    """
    assert teacher_client.patch(
        reverse("v1:medical:alert-detail", args=[peanut_alert.pk]),
        {"summary": "Edited by someone who should not"},
        format="json",
    ).status_code == 403

    peanut_alert.refresh_from_db()
    assert peanut_alert.summary == "Severe peanut allergy"


def test_parity_a_teacher_is_told_what_to_do_not_given_the_file(
    teacher_client, teacher_user, peanut_alert, consultation, rudo_enrolment,
    grade4, year,
):
    """
    ★ **Improve** MKS. Legacy had one undifferentiated `medical_details` row
    behind one borrowed permission, so the only options were everything or
    nothing. `alert` and `record` are separate codes now.
    """
    from apps.academics.models import ClassTeacher

    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=grade4, academic_year=year
    )

    alerts = teacher_client.get(
        reverse("v1:medical:staff-alerts"), {"mine": "true"}
    )
    assert alerts.status_code == 200
    row = alerts.data["rows"][0]
    assert row["action_required"]
    for clinical in ("symptoms", "treatment", "condition", "practitioner"):
        assert clinical not in row

    assert teacher_client.get(reverse("v1:medical:record-list")).status_code == 403


# ------------------------------------------------------------------- schema


def test_parity_the_learner_is_a_key_not_a_string(peanut_alert, consultation):
    """
    ★ **Deprecate** MKS. `medical_details.student_id varchar(200)` — the learner
    as free text, alongside `doctor varchar(200)` and `allergy varchar(200)`,
    even though `medical` and `allergies` both existed as tables to point at.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name IN ('medical_medicalalert', 'medical_medicalrecord')
            AND column_name IN ('learner_id', 'practitioner_id', 'allergy_type_id')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for column, data_type in rows:
        assert data_type in ("integer", "bigint"), f"{column} is {data_type}"


def test_parity_there_are_timestamps(peanut_alert, consultation, rudo, nurse_user):
    """
    ★ **Deprecate** MKS. Neither `medical`, `medical_details` nor `allergies` has
    a `created_at`, an `updated_at`, or any record of who wrote a row. This is
    health data.

    `date_captured` was `varchar(200)` in `medical` and `varchar(20)` in
    `medical_details` — the same field, two widths — and both were written as
    `date('d-m-Y h:i:sa')`, which produces a 21-character string such as
    `21-08-2026 01:23:45pm`. In the `varchar(20)` column that is one character
    too long.
    """
    assert peanut_alert.created_at is not None
    assert consultation.created_at is not None

    # And authorship is recorded when the caller is known.
    authored = medical_service.raise_alert(
        learner=rudo,
        kind="condition",
        summary="Recorded by the nurse",
        severity="low",
        user=nurse_user,
    )
    assert authored.created_by == nurse_user
    assert authored.updated_by == nurse_user

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'medical_%'
            AND column_name IN ('created_at', 'updated_at', 'recorded_on',
                                'starts_on', 'ends_on', 'accessed_at')
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, column, data_type in rows:
        expected = (
            "date"
            if column in ("recorded_on", "starts_on", "ends_on")
            else "timestamp with time zone"
        )
        assert data_type == expected, f"{table}.{column} is {data_type}"


def test_parity_severity_is_a_choice_not_free_text(rudo, peanuts):
    """
    **Deprecate** MKS. `medical_details.status varchar(200)` and
    `period varchar(200)` were free text with no defined meaning, so nothing
    could sort, filter or escalate on them.
    """
    from apps.medical.models import AlertSeverity

    field = MedicalAlert._meta.get_field("severity")
    assert field.choices
    assert {c[0] for c in field.choices} == {
        AlertSeverity.LOW,
        AlertSeverity.MODERATE,
        AlertSeverity.SEVERE,
        AlertSeverity.LIFE_THREATENING,
    }


def test_parity_active_is_a_boolean():
    """**Deprecate** MKS. `active int(11)` stood in for a boolean in all three tables."""
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT table_name, data_type
            FROM information_schema.columns
            WHERE table_name LIKE 'medical_%' AND column_name = 'is_active'
            """
        )
        rows = cursor.fetchall()

    assert rows
    for table, data_type in rows:
        assert data_type == "boolean", f"{table}.is_active is {data_type}"


def test_parity_the_allergy_column_is_not_named_after_its_table():
    """**Deprecate** MKS. `allergies.allergies varchar(200)`."""
    field_names = {f.name for f in AllergyType._meta.get_fields()}
    assert "name" in field_names
    assert "allergies" not in field_names


# ---------------------------------------------------------- ★ the audit trail


def test_parity_reads_are_recorded(nurse_client, consultation, rudo, nurse_user):
    """
    ★ **Improve** MKS. There was no audit trail of any kind on health data — not
    who wrote a row, not who read one.
    """
    assert MedicalAccessLog.objects.count() == 0

    nurse_client.get(reverse("v1:medical:history"), {"learner": rudo.pk})
    nurse_client.get(reverse("v1:medical:record-detail", args=[consultation.pk]))

    logs = MedicalAccessLog.objects.filter(learner=rudo)
    assert logs.count() == 2
    assert set(logs.values_list("action", flat=True)) == {
        "list_records",
        "view_record",
    }


def test_parity_the_access_log_is_append_only(nurse_client, consultation, rudo):
    """A log a user can edit is not an audit trail."""
    nurse_client.get(reverse("v1:medical:history"), {"learner": rudo.pk})
    log = MedicalAccessLog.objects.get()

    # There is no route to change or remove one.
    from django.urls import NoReverseMatch

    with pytest.raises(NoReverseMatch):
        reverse("v1:medical:accesslog-detail", args=[log.pk])


def test_parity_an_alert_is_withdrawn_not_destroyed(peanut_alert):
    """
    **Improve** MKS. Legacy's delete removed a department, so a withdrawn alert
    simply stayed live for ever.
    """
    medical_service.withdraw_alert(alert=peanut_alert, ended_on=date(2026, 6, 30))

    assert MedicalAlert.objects.filter(pk=peanut_alert.pk).exists()
    assert medical_service.staff_alerts()["total"] == 0


def test_parity_a_record_is_never_hard_deleted(consultation):
    """Health records are soft-deleted; the row survives."""
    consultation.delete()

    assert not MedicalRecord.objects.filter(pk=consultation.pk).exists()
    assert MedicalRecord.all_objects.filter(pk=consultation.pk).exists()
