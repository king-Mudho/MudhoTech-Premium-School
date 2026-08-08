"""
Functional parity — Protocol Step 7.

Measured against the recorded decision per rule (docs/TRACEABILITY.md).

  PRESERVE  — new behaviour must match legacy
  IMPROVE   — legacy was wrong or absent
  DEPRECATE — legacy behaviour deliberately not carried forward

Legacy sources re-read during Step 1:
  mks/application/controllers/admin/Stuattendence.php
  mks/application/models/Stuattendence_model.php
  mks/  DB: student_attendences · attendence_type · staff_attendance · staff_attendance_type
"""

from datetime import timedelta

import pytest
from django.db.utils import IntegrityError

from apps.attendance.models import AttendanceType, LearnerAttendance
from apps.attendance.services import attendance_service


def entries_for(enrolments, type_obj):
    return [
        {"enrolment": e.pk, "attendance_type": type_obj.pk} for e in enrolments
    ]


# =============================================================== PRESERVE


@pytest.mark.django_db
def test_parity_attendance_attaches_to_the_enrolment(enrolments, types, today):
    """
    PRESERVE. Legacy `student_attendences.student_session_id` tied each mark to
    the enrolment — the year AND class the learner was in — not to the learner
    directly. Kept, because it is the right grain.
    """
    mark = LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["present"]
    )
    assert mark.enrolment.academic_year_id is not None
    assert mark.enrolment.class_section_id is not None


@pytest.mark.django_db
def test_parity_register_shows_marked_and_unmarked_learners(
    year, grade4, enrolments, types, today
):
    """
    PRESERVE. Legacy built the sheet with a LEFT JOIN from student_session to
    student_attendences so unmarked learners still appeared. Same behaviour,
    expressed as ORM instead of a hand-built SQL string.
    """
    LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["present"]
    )
    rows = attendance_service.class_register(
        academic_year=year, class_section=grade4, date=today
    )
    assert len(rows) == 3
    assert sum(1 for r in rows if r["mark"] is not None) == 1


@pytest.mark.django_db
def test_parity_register_excludes_inactive_learners(
    year, grade4, enrolments, learners, today
):
    """PRESERVE. Legacy filtered `students.is_active = 'yes'` on the register."""
    from apps.learners.services import admission_service

    admission_service.set_learner_active(learner=learners[0], is_active=False)
    rows = attendance_service.class_register(
        academic_year=year, class_section=grade4, date=today
    )
    assert len(rows) == 2


@pytest.mark.django_db
def test_parity_bulk_register_save_preserved(year, grade4, enrolments, types, today):
    """
    PRESERVE. Legacy saved the whole class in one form post, looping the
    enrolment ids. Same shape, one call.
    """
    result = attendance_service.mark_learner_register(
        academic_year=year,
        class_section=grade4,
        date=today,
        entries=entries_for(enrolments, types["present"]),
    )
    assert result["created"] == 3


@pytest.mark.django_db
def test_parity_holiday_marking_preserved(year, grade4, enrolments, types, today):
    """
    PRESERVE (intent) / IMPROVE (mechanism). Legacy had a 'holiday' checkbox that
    set every learner's type — by hardcoding `attendence_type_id = 5`.
    """
    attendance_service.mark_class_holiday(
        academic_year=year, class_section=grade4, date=today
    )
    assert (
        LearnerAttendance.objects.filter(attendance_type__code="holiday").count() == 3
    )


@pytest.mark.django_db
def test_parity_absence_list_is_produced(year, grade4, enrolments, types, today):
    """
    PRESERVE. Legacy built `$absent_student_list` and passed it to
    `mailsmsconf->mailsms('absent_attendence', ...)`. The list is still produced;
    dispatch lands with the Messaging module.
    """
    result = attendance_service.mark_learner_register(
        academic_year=year,
        class_section=grade4,
        date=today,
        entries=[{"enrolment": enrolments[0].pk, "attendance_type": types["absent"].pk}],
    )
    assert result["newly_absent"] == [enrolments[0].pk]


# ================================================================ IMPROVE


@pytest.mark.django_db
def test_parity_no_duplicate_marks(enrolments, types, today):
    """
    IMPROVE — BR-ATT-002. ★

    Legacy had NO unique constraint on (student_session_id, date). Insert-vs-update
    was decided by a hidden `attendendence_id` form field; a stale value or a
    double submit silently wrote a second mark for the same learner and day, and
    every count query would then double-count them.
    """
    LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["present"]
    )
    with pytest.raises(IntegrityError):
        LearnerAttendance.objects.create(
            enrolment=enrolments[0], date=today, attendance_type=types["absent"]
        )


@pytest.mark.django_db
def test_parity_correcting_to_absent_now_reports_it(
    year, grade4, enrolments, types, today
):
    """
    IMPROVE — BR-ATT-006. ★

    Legacy collected absentees only on the INSERT branch
    (`if ($checkForUpdate != 0) {...update...} else {...insert + collect...}`),
    so correcting a learner from present to absent notified nobody.
    """
    attendance_service.mark_learner_register(
        academic_year=year,
        class_section=grade4,
        date=today,
        entries=entries_for(enrolments, types["present"]),
    )
    result = attendance_service.mark_learner_register(
        academic_year=year,
        class_section=grade4,
        date=today,
        entries=[{"enrolment": enrolments[0].pk, "attendance_type": types["absent"].pk}],
    )
    assert result["newly_absent"] == [enrolments[0].pk]


@pytest.mark.django_db
def test_parity_future_dates_rejected(year, grade4, enrolments, types, today):
    """
    IMPROVE — BR-ATT-007. Legacy accepted whatever date the form supplied, so a
    register could be taken for next week.
    """
    with pytest.raises(attendance_service.AttendanceError):
        attendance_service.mark_learner_register(
            academic_year=year,
            class_section=grade4,
            date=today + timedelta(days=1),
            entries=entries_for(enrolments, types["present"]),
        )


@pytest.mark.django_db
def test_parity_cross_class_marking_rejected(
    year, grade4, grade5, enrolments, types, today
):
    """
    IMPROVE — BR-ATT-003. Legacy looped whatever enrolment ids the form posted
    and trusted them; nothing checked they belonged to the class being marked.
    """
    from apps.learners.models import Enrolment, Learner

    outsider = Learner.objects.create(
        admission_no="ADM-OUT", first_name="Out", last_name="Sider", gender="male"
    )
    other = Enrolment.objects.create(
        learner=outsider, academic_year=year, class_section=grade5
    )
    with pytest.raises(attendance_service.AttendanceError):
        attendance_service.mark_learner_register(
            academic_year=year,
            class_section=grade4,
            date=today,
            entries=entries_for([other], types["present"]),
        )


@pytest.mark.django_db
def test_parity_attendance_rate_is_new(enrolments, types, today):
    """
    IMPROVE — BR-ATT-005. Legacy `count_attendance_obj()` counted rows per type
    and nothing more — there was no attendance rate, and no notion that a school
    holiday should not count against a learner.
    """
    enrolment = enrolments[0]
    day = today
    for attendance_type in (types["present"], types["absent"], types["holiday"]):
        LearnerAttendance.objects.create(
            enrolment=enrolment, date=day, attendance_type=attendance_type
        )
        day -= timedelta(days=1)

    summary = attendance_service.learner_attendance_summary(enrolment=enrolment)
    assert summary["days_counted"] == 2      # holiday excluded
    assert summary["attendance_rate"] == 50.0


@pytest.mark.django_db
def test_parity_semantic_codes_replace_magic_ids(types):
    """
    IMPROVE. Legacy hardcoded `attendence_type_id = 5` for Holiday in the
    controller and read the absent id from `config/mailsms.php` — both magic
    numbers bound to seed-row ids that any reseed could change.
    """
    assert types["holiday"].code == "holiday"
    assert types["absent"].counts_as_absence is True
    # Behaviour never keys off a primary key.
    assert AttendanceType.objects.get(code="holiday").is_excluded_from_rate is True


# =============================================================== DEPRECATE


@pytest.mark.django_db
def test_parity_no_html_in_the_database(types):
    """
    DEPRECATE — BR-ATT-001. ★

    Legacy `attendence_type.key_value` held raw HTML:
      '<b class="text text-success">P</b>'
    Presentation markup in a data column cannot be restyled, translated, or
    rendered anywhere that is not HTML — and it is an injection surface.
    """
    for attendance_type in AttendanceType.objects.all():
        assert "<" not in attendance_type.short_code
        assert "class=" not in attendance_type.short_code


@pytest.mark.django_db
def test_parity_single_type_table(types):
    """
    DEPRECATE. Legacy maintained two tables — `attendence_type` and
    `staff_attendance_type` — with identical structure and near-identical rows,
    so a change had to be made twice.
    """
    from django.apps import apps

    model_names = {m.__name__ for m in apps.get_app_config("attendance").get_models()}
    assert "StaffAttendanceType" not in model_names
    assert "AttendanceType" in model_names


@pytest.mark.django_db
def test_parity_booleans_are_native(types, enrolments, today):
    """
    DEPRECATE. Legacy `student_attendences.is_active` was varchar 'yes'/'no'
    while `staff_attendance.is_active` was an int — the same concept, two types,
    in two tables that sat side by side.
    """
    attendance_type = types["present"]
    assert isinstance(attendance_type.is_active, bool)
    assert isinstance(attendance_type.counts_as_absence, bool)
