"""API tests — routes, permissions, the alert/record boundary, exports."""

from datetime import date

import pytest
from django.urls import reverse

from apps.medical.models import MedicalAccessLog
from apps.medical.services import medical_service

pytestmark = pytest.mark.django_db


# --------------------------------------------------------------- registers


def test_list_practitioners(nurse_client, doctor):
    r = nurse_client.get(reverse("v1:medical:practitioner-list"))
    assert r.status_code == 200
    assert r.data["results"][0]["name"] == "Dr T Marufu"


def test_a_practitioner_on_records_cannot_be_deleted(nurse_client, consultation, doctor):
    """
    ★ And deleting one deletes a *practitioner*. In MKS, `Medical::delete()`
    called `departments_model->remove($id)`.
    """
    r = nurse_client.delete(
        reverse("v1:medical:practitioner-detail", args=[doctor.pk])
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "practitioner_has_records"


def test_deleting_a_practitioner_deletes_only_that_practitioner(nurse_client, db, seeded):
    from apps.medical.models import MedicalPractitioner

    other = MedicalPractitioner.objects.create(name="Dr Unused")
    r = nurse_client.delete(
        reverse("v1:medical:practitioner-detail", args=[other.pk])
    )
    assert r.status_code == 204
    assert not MedicalPractitioner.objects.filter(pk=other.pk).exists()


def test_an_allergy_in_use_cannot_be_deleted(nurse_client, peanut_alert, peanuts):
    r = nurse_client.delete(reverse("v1:medical:allergy-detail", args=[peanuts.pk]))
    assert r.status_code == 409
    assert r.data["error"]["code"] == "allergy_in_use"


def test_allergies_report_their_use(nurse_client, peanut_alert, peanuts):
    r = nurse_client.get(reverse("v1:medical:allergy-list"))
    row = next(x for x in r.data["results"] if x["name"] == "Peanuts")
    assert row["alert_count"] == 1


# ------------------------------------------------------------------ alerts


def test_raise_an_alert(nurse_client, rudo, peanuts):
    r = nurse_client.post(
        reverse("v1:medical:alert-list"),
        {
            "learner": rudo.pk,
            "kind": "allergy",
            "allergy_type": peanuts.pk,
            "summary": "Severe peanut allergy",
            "severity": "life_threatening",
            "action_required": "Adrenaline pen, then call 994.",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["is_staff_visible"] is True
    assert r.data["allergy_name"] == "Peanuts"


def test_a_serious_alert_without_an_action_is_a_conflict(nurse_client, rudo, peanuts):
    r = nurse_client.post(
        reverse("v1:medical:alert-list"),
        {
            "learner": rudo.pk,
            "kind": "allergy",
            "allergy_type": peanuts.pk,
            "summary": "Severe peanut allergy",
            "severity": "severe",
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "action_required"


def test_an_allergy_alert_without_a_type_is_a_conflict(nurse_client, rudo):
    r = nurse_client.post(
        reverse("v1:medical:alert-list"),
        {
            "learner": rudo.pk,
            "kind": "allergy",
            "summary": "Allergic to something",
            "severity": "low",
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "allergy_type_required"


def test_withdraw_an_alert(nurse_client, peanut_alert):
    r = nurse_client.post(
        reverse("v1:medical:alert-withdraw", args=[peanut_alert.pk]),
        {"ended_on": "2026-06-30"},
        format="json",
    )
    assert r.status_code == 200
    assert r.data["is_active"] is False
    assert r.data["ends_on"] == "2026-06-30"


def test_an_alert_cannot_be_deleted(nurse_client, peanut_alert):
    """Alerts are withdrawn, not destroyed."""
    r = nurse_client.delete(reverse("v1:medical:alert-detail", args=[peanut_alert.pk]))
    assert r.status_code == 405


# ----------------------------------------------------------------- records


def test_record_a_consultation(nurse_client, rudo, doctor):
    r = nurse_client.post(
        reverse("v1:medical:record-list"),
        {
            "learner": rudo.pk,
            "condition": "Asthma review",
            "recorded_on": "2026-03-01",
            "practitioner": doctor.pk,
            "follow_up_on": "2026-09-01",
        },
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["practitioner_name"] == "Dr T Marufu"


def test_a_follow_up_before_the_record_is_a_conflict(nurse_client, rudo):
    r = nurse_client.post(
        reverse("v1:medical:record-list"),
        {
            "learner": rudo.pk,
            "condition": "Review",
            "recorded_on": "2026-03-01",
            "follow_up_on": "2026-01-01",
        },
        format="json",
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "follow_up_before_record"


def test_reading_one_record_is_logged(nurse_client, consultation, nurse_user):
    assert MedicalAccessLog.objects.count() == 0

    r = nurse_client.get(reverse("v1:medical:record-detail", args=[consultation.pk]))
    assert r.status_code == 200

    log = MedicalAccessLog.objects.get()
    assert log.user == nurse_user
    assert log.record_id == consultation.pk
    assert log.action == "view_record"


def test_a_record_cannot_be_deleted(nurse_client, consultation):
    r = nurse_client.delete(reverse("v1:medical:record-detail", args=[consultation.pk]))
    assert r.status_code == 405


# ------------------------------------------------------------------ reports


def test_staff_alerts(nurse_client, peanut_alert, mild_alert):
    r = nurse_client.get(reverse("v1:medical:staff-alerts"))
    assert r.status_code == 200
    assert r.data["total"] == 1, "only severe and life-threatening"
    assert r.data["rows"][0]["action_required"].startswith("Administer adrenaline")


def test_staff_alerts_export(nurse_client, peanut_alert):
    r = nurse_client.get(reverse("v1:medical:staff-alerts"), {"export": "csv"})
    assert r.status_code == 200
    assert r["Content-Type"] == "text/csv"
    body = r.content.decode()
    assert "ADM00801" in body and "adrenaline" in body


def test_learner_history_needs_a_learner(nurse_client):
    r = nurse_client.get(reverse("v1:medical:history"))
    assert r.status_code == 400
    assert r.data["error"]["code"] == "learner_required"


def test_learner_history(nurse_client, consultation, rudo):
    r = nurse_client.get(reverse("v1:medical:history"), {"learner": rudo.pk})
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["rows"][0]["condition"] == "Anaphylaxis review"
    assert MedicalAccessLog.objects.count() == 1, "the read is logged"


def test_follow_ups(nurse_client, consultation):
    r = nurse_client.get(reverse("v1:medical:follow-ups"), {"as_of": "2026-08-20"})
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["rows"][0]["days_overdue"] == 10


def test_follow_ups_export(nurse_client, consultation):
    r = nurse_client.get(
        reverse("v1:medical:follow-ups"), {"as_of": "2026-08-20", "export": "csv"}
    )
    assert r.status_code == 200
    assert "Anaphylaxis review" in r.content.decode()


def test_record_list_logs_each_learner_returned(nurse_client, nurse_user, consultation, rudo):
    response = nurse_client.get(reverse("v1:medical:record-list"), {"learner": rudo.pk})
    assert response.status_code == 200
    assert [row["id"] for row in response.data["results"]] == [consultation.pk]
    assert MedicalAccessLog.objects.filter(user=nurse_user, learner=rudo, action="list_records", note="Clinical record list").count() == 1


def test_clinical_record_edit_enforces_date_and_learner_consistency(nurse_client, consultation, tapiwa):
    url = reverse("v1:medical:record-detail", args=[consultation.pk])
    assert nurse_client.patch(url, {"follow_up_on": "2020-01-01"}, format="json").status_code == 400
    assert nurse_client.patch(url, {"learner": tapiwa.pk}, format="json").status_code == 400
    consultation.refresh_from_db()
    assert consultation.learner_id != tapiwa.pk


def test_alert_edit_cannot_remove_required_safety_action(nurse_client, peanut_alert):
    url = reverse("v1:medical:alert-detail", args=[peanut_alert.pk])
    previous_action = peanut_alert.action_required
    response = nurse_client.patch(url, {"severity": "life_threatening", "action_required": ""}, format="json")
    assert response.status_code == 400
    peanut_alert.refresh_from_db()
    assert peanut_alert.action_required == previous_action


def test_follow_up_list_and_export_log_the_learners_returned(nurse_client, nurse_user, consultation, rudo):
    url = reverse("v1:medical:follow-ups")
    assert nurse_client.get(url, {"as_of": "2026-08-20"}).status_code == 200
    assert nurse_client.get(url, {"as_of": "2026-08-20", "export": "csv"}).status_code == 200
    logs = MedicalAccessLog.objects.filter(user=nurse_user, learner=rudo)
    assert set(logs.values_list("action", "note")) == {("list_records", "Follow-up list"), ("export", "Follow-up export")}


def test_the_access_log(admin_client, nurse_client, consultation, rudo):
    nurse_client.get(reverse("v1:medical:history"), {"learner": rudo.pk})

    r = admin_client.get(reverse("v1:medical:access-log"))
    assert r.status_code == 200
    assert r.data["total"] == 1
    assert r.data["rows"][0]["user"] == "med-nurse"


def test_the_access_log_exports(admin_client, nurse_client, consultation, rudo):
    nurse_client.get(reverse("v1:medical:history"), {"learner": rudo.pk})
    r = admin_client.get(reverse("v1:medical:access-log"), {"export": "csv"})
    assert r.status_code == 200
    assert "med-nurse" in r.content.decode()


def test_a_bad_date_is_a_400(nurse_client):
    r = nurse_client.get(reverse("v1:medical:staff-alerts"), {"as_of": "not-a-date"})
    assert r.status_code == 400
    assert r.data["error"]["code"] == "invalid_date"


# -------------------------------------------------------- ★ the permissions


def test_a_teacher_sees_alerts_but_not_records(
    teacher_client, teacher_user, peanut_alert, consultation, rudo_enrolment,
    grade4, year,
):
    """
    ★ **The boundary this module exists to draw.**

    MKS gated the whole undifferentiated record on the Academics `class` code,
    so a teacher either saw everything or nothing.
    """
    from apps.academics.models import ClassTeacher

    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=grade4, academic_year=year
    )

    alerts = teacher_client.get(
        reverse("v1:medical:staff-alerts"), {"mine": "true"}
    )
    assert alerts.status_code == 200
    assert alerts.data["total"] == 1

    # The clinical record is not theirs.
    assert teacher_client.get(reverse("v1:medical:record-list")).status_code == 403
    assert teacher_client.get(
        reverse("v1:medical:history"), {"learner": rudo_enrolment.learner_id}
    ).status_code == 403
    assert teacher_client.get(reverse("v1:medical:follow-ups")).status_code == 403


def test_a_teacher_sees_only_their_own_learners(
    teacher_client, teacher_user, peanut_alert, tapiwa, tapiwa_enrolment,
    rudo_enrolment, grade4, grade5, year,
):
    from apps.academics.models import ClassTeacher

    medical_service.raise_alert(
        learner=tapiwa,
        kind="condition",
        summary="Asthma",
        severity="severe",
        action_required="Inhaler in the front office.",
    )
    ClassTeacher.objects.create(
        teacher=teacher_user, class_section=grade4, academic_year=year
    )

    r = teacher_client.get(reverse("v1:medical:staff-alerts"), {"mine": "true"})
    assert r.data["total"] == 1
    assert r.data["rows"][0]["admission_no"] == "ADM00801"


def test_teacher_alert_access_is_scoped_even_without_mine_filter(
    teacher_client, teacher_user, peanut_alert, tapiwa, tapiwa_enrolment,
    rudo_enrolment, grade4, year,
):
    from apps.academics.models import ClassTeacher

    other = medical_service.raise_alert(
        learner=tapiwa, kind="condition", summary="Asthma", severity="severe",
        action_required="Inhaler in the front office.",
    )
    ClassTeacher.objects.create(teacher=teacher_user, class_section=grade4, academic_year=year)
    for params in ({}, {"mine": "false"}):
        response = teacher_client.get(reverse("v1:medical:staff-alerts"), params)
        assert response.status_code == 200
        assert [row["learner"] for row in response.data["rows"]] == [rudo_enrolment.learner_id]
    listing = teacher_client.get(reverse("v1:medical:alert-list"))
    assert listing.status_code == 200
    assert [row["id"] for row in listing.data["results"]] == [peanut_alert.pk]
    assert teacher_client.get(reverse("v1:medical:alert-detail", args=[other.pk])).status_code == 404


def test_teacher_without_current_assignment_cannot_view_alert(
    teacher_client, peanut_alert, rudo_enrolment,
):
    assert teacher_client.get(reverse("v1:medical:staff-alerts")).data["total"] == 0
    assert teacher_client.get(reverse("v1:medical:alert-list")).data["results"] == []


def test_teacher_cannot_view_alert_after_enrolment_is_inactive(
    teacher_client, teacher_user, peanut_alert, rudo_enrolment, grade4, year,
):
    from apps.academics.models import ClassTeacher

    ClassTeacher.objects.create(teacher=teacher_user, class_section=grade4, academic_year=year)
    rudo_enrolment.is_active = False
    rudo_enrolment.save(update_fields=["is_active"])
    assert teacher_client.get(reverse("v1:medical:staff-alerts")).data["total"] == 0
    assert teacher_client.get(reverse("v1:medical:alert-list")).data["results"] == []


def test_a_teacher_cannot_raise_or_withdraw_an_alert(
    teacher_client, rudo, peanuts, peanut_alert
):
    """Read-only: a teacher is told, not asked to decide."""
    r = teacher_client.post(
        reverse("v1:medical:alert-list"),
        {"learner": rudo.pk, "kind": "condition", "summary": "x", "severity": "low"},
        format="json",
    )
    assert r.status_code == 403
    assert teacher_client.post(
        reverse("v1:medical:alert-withdraw", args=[peanut_alert.pk]), {}, format="json"
    ).status_code == 403


def test_an_admin_manages_registers_but_not_clinical_records(
    admin_client, consultation, rudo, doctor
):
    """
    An administrator keeps the practitioner and allergy registers and can audit
    who read what — but a child's consultation history is not administrative
    data.
    """
    assert admin_client.get(reverse("v1:medical:practitioner-list")).status_code == 200
    assert admin_client.get(reverse("v1:medical:allergy-list")).status_code == 200
    assert admin_client.get(reverse("v1:medical:access-log")).status_code == 200

    assert admin_client.get(reverse("v1:medical:record-list")).status_code == 403
    assert admin_client.get(
        reverse("v1:medical:history"), {"learner": rudo.pk}
    ).status_code == 403


def test_the_nurse_holds_the_clinical_record(nurse_client, consultation, rudo):
    """
    Separating `alert` from `record` only means something if someone holds
    `record` — otherwise it is the payroll gap again, where nobody could do the
    job.
    """
    assert nurse_client.get(reverse("v1:medical:record-list")).status_code == 200
    assert nurse_client.get(
        reverse("v1:medical:history"), {"learner": rudo.pk}
    ).status_code == 200


def test_a_cashier_is_locked_out_entirely(cashier_client, rudo):
    """`HasModulePermission` fails closed — no medical grant, nothing at all."""
    assert cashier_client.get(reverse("v1:medical:staff-alerts")).status_code == 403
    assert cashier_client.get(reverse("v1:medical:record-list")).status_code == 403
    assert cashier_client.get(reverse("v1:medical:allergy-list")).status_code == 403


def test_anonymous_is_rejected():
    from rest_framework.test import APIClient

    client = APIClient()
    assert client.get(reverse("v1:medical:staff-alerts")).status_code in (401, 403)
    assert client.get(reverse("v1:medical:record-list")).status_code in (401, 403)


# ------------------------------------------------------- audit, 2026-12-04


def test_a_class_lists_only_this_years_learners(nurse_client, peanut_alert, rudo, year, grade4, grade5):
    """
    BR-MED-007. Rudo was in Grade 4 A last year and is in Grade 5 B now. The
    Grade 4 A list matched any enrolment ever, so it still showed her alert.
    """
    from apps.learners.models import Enrolment
    from apps.schoolsettings.models import AcademicYear

    last_year = AcademicYear.objects.create(
        name="2025", start_date=date(2025, 1, 6), end_date=date(2025, 12, 5)
    )
    Enrolment.objects.create(learner=rudo, academic_year=last_year, class_section=grade4)
    Enrolment.objects.create(learner=rudo, academic_year=year, class_section=grade5)

    old_class = nurse_client.get(reverse("v1:medical:staff-alerts"), {"class_section": grade4.pk})
    new_class = nurse_client.get(reverse("v1:medical:staff-alerts"), {"class_section": grade5.pk})

    assert old_class.data["total"] == 0
    assert new_class.data["total"] == 1


def test_a_learner_who_has_left_is_not_on_the_staff_list(nurse_client, peanut_alert, rudo):
    """BR-MED-007. A withdrawn learner's alerts left the list with them."""
    from apps.learners.services import admission_service

    admission_service.set_learner_active(learner=rudo, is_active=False)

    r = nurse_client.get(reverse("v1:medical:staff-alerts"))
    assert r.data["total"] == 0
    # The alert itself is kept, for when they come back.
    peanut_alert.refresh_from_db()
    assert peanut_alert.is_active


def test_editing_a_record_logs_the_record_it_returns(nurse_client, nurse_user, consultation):
    """BR-MED-003. An edit returns the whole clinical record, so it is a read too."""
    r = nurse_client.patch(
        reverse("v1:medical:record-detail", args=[consultation.pk]),
        {"outcome": "Recovered"},
        format="json",
    )
    assert r.status_code == 200
    log = MedicalAccessLog.objects.get()
    assert (log.user, log.record_id, log.action) == (nurse_user, consultation.pk, "edit_record")
