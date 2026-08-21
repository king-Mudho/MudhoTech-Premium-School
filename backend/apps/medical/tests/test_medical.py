"""
Alerts, records and who may see which.

The module's central rule is the split: a class teacher is told what to do about
a child's allergy without being handed the child's consultation history.
"""

from datetime import date

import pytest

from apps.medical.models import (
    AccessAction,
    MedicalAccessLog,
    MedicalAlert,
    MedicalRecord,
)
from apps.medical.services import medical_service
from apps.medical.services.medical_service import MedicalError

pytestmark = pytest.mark.django_db


# --------------------------------------------------------------- ★ the split


def test_a_teacher_sees_the_action_not_the_history(
    peanut_alert, consultation, rudo, grade4, rudo_enrolment
):
    """
    ★ **The rule this module exists for.**

    Legacy had one undifferentiated `medical_details` row behind one borrowed
    permission, so a teacher either saw everything or nothing.
    """
    result = medical_service.staff_alerts(class_section=grade4)
    row = result["rows"][0]

    assert row["summary"] == "Severe peanut allergy"
    assert "adrenaline pen" in row["action_required"]
    assert row["medication_location"] == "Front office first-aid cupboard"

    # The clinical detail is not in this payload at all.
    assert "symptoms" not in row
    assert "treatment" not in row
    assert "practitioner" not in row
    assert "condition" not in row


def test_only_serious_alerts_reach_staff(peanut_alert, mild_alert):
    """
    A lactose intolerance is not something to hand every teacher. Severe and
    life-threatening are.
    """
    result = medical_service.staff_alerts()
    summaries = [row["summary"] for row in result["rows"]]

    assert "Severe peanut allergy" in summaries
    assert "Lactose intolerant" not in summaries
    assert result["total"] == 1


def test_a_serious_alert_must_say_what_to_do(rudo, peanuts):
    """BR-MED-001. An alert nobody can act on is not an alert."""
    with pytest.raises(MedicalError) as exc:
        medical_service.raise_alert(
            learner=rudo,
            kind="allergy",
            allergy_type=peanuts,
            summary="Severe peanut allergy",
            severity="life_threatening",
        )
    assert exc.value.code == "action_required"


def test_a_low_severity_alert_needs_no_action(tapiwa):
    alert = medical_service.raise_alert(
        learner=tapiwa, kind="dietary", summary="Vegetarian", severity="low"
    )
    assert alert.pk is not None


# ------------------------------------------------------------------- alerts


def test_an_allergy_alert_names_the_allergy(rudo):
    """
    ★ BR-MED-006. Legacy's `medical_details.allergy varchar(200)` was typed by
    hand, so "peanut", "peanuts" and "Peanut" were three different allergies.
    """
    with pytest.raises(MedicalError) as exc:
        medical_service.raise_alert(
            learner=rudo,
            kind="allergy",
            summary="Allergic to something",
            severity="low",
        )
    assert exc.value.code == "allergy_type_required"


def test_an_alert_needs_a_summary(rudo):
    with pytest.raises(MedicalError) as exc:
        medical_service.raise_alert(
            learner=rudo, kind="condition", summary="   ", severity="low"
        )
    assert exc.value.code == "summary_required"


def test_an_alert_cannot_end_before_it_starts(rudo):
    with pytest.raises(MedicalError) as exc:
        medical_service.raise_alert(
            learner=rudo,
            kind="condition",
            summary="Broken arm",
            severity="low",
            starts_on=date(2026, 3, 1),
            ends_on=date(2026, 2, 1),
        )
    assert exc.value.code == "ends_before_starts"


def test_withdrawing_an_alert_keeps_it(peanut_alert):
    """
    ★ BR-MED-005. Legacy's delete would have removed a **department** instead,
    so nothing was ever withdrawn correctly.
    """
    medical_service.withdraw_alert(
        alert=peanut_alert, ended_on=date(2026, 6, 30)
    )
    peanut_alert.refresh_from_db()

    assert peanut_alert.is_active is False
    assert peanut_alert.ends_on == date(2026, 6, 30)
    assert MedicalAlert.objects.filter(pk=peanut_alert.pk).exists()
    assert medical_service.staff_alerts()["total"] == 0


def test_an_alert_cannot_be_withdrawn_twice(peanut_alert):
    medical_service.withdraw_alert(alert=peanut_alert)
    with pytest.raises(MedicalError) as exc:
        medical_service.withdraw_alert(alert=peanut_alert)
    assert exc.value.code == "already_withdrawn"


def test_an_expired_alert_stops_appearing(rudo):
    """
    Legacy had `active int(11)` and no dates, so an alert for a broken arm stayed
    on the record for ever.
    """
    medical_service.raise_alert(
        learner=rudo,
        kind="condition",
        summary="Arm in a cast",
        severity="severe",
        action_required="No contact sport.",
        starts_on=date(2026, 1, 10),
        ends_on=date(2026, 3, 10),
    )
    assert medical_service.staff_alerts(as_of=date(2026, 2, 1))["total"] == 1
    assert medical_service.staff_alerts(as_of=date(2026, 5, 1))["total"] == 0


def test_a_future_alert_does_not_appear_yet(rudo):
    medical_service.raise_alert(
        learner=rudo,
        kind="medication",
        summary="Starts new medication",
        severity="severe",
        action_required="Give at 10am.",
        starts_on=date(2026, 9, 1),
    )
    assert medical_service.staff_alerts(as_of=date(2026, 5, 1))["total"] == 0
    assert medical_service.staff_alerts(as_of=date(2026, 9, 2))["total"] == 1


# ------------------------------------------------------------------ records


def test_a_record_needs_a_condition(rudo):
    with pytest.raises(MedicalError) as exc:
        medical_service.record_consultation(learner=rudo, condition="  ")
    assert exc.value.code == "condition_required"


def test_a_follow_up_cannot_precede_the_consultation(rudo):
    with pytest.raises(MedicalError) as exc:
        medical_service.record_consultation(
            learner=rudo,
            condition="Asthma review",
            recorded_on=date(2026, 3, 1),
            follow_up_on=date(2026, 2, 1),
        )
    assert exc.value.code == "follow_up_before_record"


def test_a_record_cannot_borrow_another_learners_alert(tapiwa, peanut_alert):
    with pytest.raises(MedicalError) as exc:
        medical_service.record_consultation(
            learner=tapiwa, condition="Review", alert=peanut_alert
        )
    assert exc.value.code == "alert_learner_mismatch"


def test_the_practitioner_is_a_key(consultation, doctor):
    """
    ★ BR-MED-006. Legacy's `medical_details.doctor varchar(200)` was the doctor's
    name typed in each time, though `medical` existed as a table to point at.
    """
    assert consultation.practitioner_id == doctor.pk

    doctor.name = "Dr T Marufu-Chuma"
    doctor.save(update_fields=["name"])
    consultation.refresh_from_db()
    assert consultation.practitioner.name == "Dr T Marufu-Chuma"


# ------------------------------------------------------------ ★ access log


def test_reading_a_history_is_logged(consultation, rudo, nurse_user):
    """
    ★ BR-MED-003. Legacy kept **no audit trail at all** — not who wrote a row,
    not who read one, not even when it was created.
    """
    assert MedicalAccessLog.objects.count() == 0

    medical_service.learner_history(learner=rudo, user=nurse_user)

    log = MedicalAccessLog.objects.get()
    assert log.user == nurse_user
    assert log.learner == rudo
    assert log.action == AccessAction.LIST_RECORDS
    assert "1 record" in log.note


def test_a_history_read_without_a_user_is_not_logged(consultation, rudo):
    """Internal calls that hand data to nobody are not accesses."""
    medical_service.learner_history(learner=rudo)
    assert MedicalAccessLog.objects.count() == 0


def test_the_access_report_says_who_looked(consultation, rudo, nurse_user):
    medical_service.learner_history(learner=rudo, user=nurse_user)
    result = medical_service.access_report(learner=rudo)

    assert result["total"] == 1
    assert result["rows"][0]["user"] == "med-nurse"
    assert result["rows"][0]["admission_no"] == "ADM00801"


def test_the_access_log_survives_a_deleted_user(consultation, rudo, nurse_user):
    """A log that vanishes with its subject is not an audit trail."""
    medical_service.learner_history(learner=rudo, user=nurse_user)
    nurse_user.delete()

    result = medical_service.access_report(learner=rudo)
    assert result["total"] == 1
    assert result["rows"][0]["user"] == "(deleted user)"


# ------------------------------------------------------------------ reports


def test_the_history_reads_oldest_first(rudo, doctor, nurse_user):
    medical_service.record_consultation(
        learner=rudo, condition="Second", recorded_on=date(2026, 5, 1)
    )
    medical_service.record_consultation(
        learner=rudo, condition="First", recorded_on=date(2026, 2, 1)
    )
    result = medical_service.learner_history(learner=rudo, user=nurse_user)

    assert [row["condition"] for row in result["rows"]] == ["First", "Second"]


def test_follow_ups_due(consultation, rudo):
    """Legacy had nowhere to put a follow-up date, so nothing could chase one."""
    assert medical_service.follow_ups_due(as_of=date(2026, 7, 1))["total"] == 0

    result = medical_service.follow_ups_due(as_of=date(2026, 8, 20))
    assert result["total"] == 1
    assert result["rows"][0]["days_overdue"] == 10
    assert result["rows"][0]["condition"] == "Anaphylaxis review"


def test_staff_alerts_narrow_to_a_class(
    peanut_alert, rudo_enrolment, tapiwa_enrolment, tapiwa, grade4, grade5
):
    medical_service.raise_alert(
        learner=tapiwa,
        kind="condition",
        summary="Asthma",
        severity="severe",
        action_required="Inhaler in the front office.",
    )
    assert medical_service.staff_alerts()["total"] == 2
    assert medical_service.staff_alerts(class_section=grade4)["total"] == 1
    assert medical_service.staff_alerts(class_section=grade5)["total"] == 1


def test_a_learner_with_no_records_has_an_empty_history(tapiwa, nurse_user):
    result = medical_service.learner_history(learner=tapiwa, user=nurse_user)
    assert result["rows"] == []
    assert result["total"] == 0
