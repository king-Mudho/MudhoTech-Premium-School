"""Attendance rules — BR-ATT-001..007."""

from datetime import timedelta

import pytest
from django.db.utils import IntegrityError

from apps.attendance.models import AttendanceType, LearnerAttendance, StaffAttendance
from apps.attendance.services import attendance_service


def entries_for(enrolments, type_obj, remark=""):
    return [
        {"enrolment": e.pk, "attendance_type": type_obj.pk, "remark": remark}
        for e in enrolments
    ]


# ---------------------------------------------------------------- BR-ATT-001


@pytest.mark.django_db
def test_short_codes_are_plain_text(types):
    """
    BR-ATT-001 (Deprecate). Legacy `attendence_type.key_value` stored raw HTML —
    `<b class="text text-success">P</b>` — so presentation markup lived in a data
    column and could not be restyled, translated, or rendered as anything but HTML.
    """
    for attendance_type in types.values():
        assert "<" not in attendance_type.short_code
        assert ">" not in attendance_type.short_code


@pytest.mark.django_db
def test_one_type_table_serves_both_registers(types):
    """Legacy had two near-identical tables: attendence_type and staff_attendance_type."""
    assert AttendanceType.objects.filter(applies_to__in=("both", "learner")).exists()
    assert AttendanceType.objects.filter(applies_to__in=("both", "staff")).exists()


@pytest.mark.django_db
def test_behaviour_is_driven_by_semantic_codes(types):
    """
    Legacy hardcoded `attendence_type_id = 5` for Holiday in the controller and
    read the absent id from a config file — magic numbers tied to seed rows.
    """
    assert types["absent"].counts_as_absence is True
    assert types["present"].counts_as_absence is False
    assert types["holiday"].is_excluded_from_rate is True


# ---------------------------------------------------------------- BR-ATT-002


@pytest.mark.django_db
def test_a_learner_can_only_be_marked_once_per_day(enrolments, types, today):
    """
    BR-ATT-002 (Improve). Legacy had no unique constraint; insert-vs-update was
    decided by a hidden `attendendence_id` form field, so a stale field or a
    double submit wrote a second row for the same learner and day.
    """
    LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["present"]
    )
    with pytest.raises(IntegrityError):
        LearnerAttendance.objects.create(
            enrolment=enrolments[0], date=today, attendance_type=types["absent"]
        )


@pytest.mark.django_db
def test_re_marking_corrects_rather_than_duplicating(
    year, grade4, enrolments, types, today
):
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
        entries=entries_for(enrolments, types["absent"]),
    )

    assert result["created"] == 0
    assert result["updated"] == 3
    assert LearnerAttendance.objects.count() == 3
    assert LearnerAttendance.objects.filter(
        attendance_type=types["absent"]
    ).count() == 3


@pytest.mark.django_db
def test_marking_a_register_creates_one_row_per_learner(
    year, grade4, enrolments, types, today
):
    result = attendance_service.mark_learner_register(
        academic_year=year,
        class_section=grade4,
        date=today,
        entries=entries_for(enrolments, types["present"]),
    )
    assert result["created"] == 3
    assert LearnerAttendance.objects.count() == 3


# ---------------------------------------------------------------- BR-ATT-003


@pytest.mark.django_db
def test_cannot_mark_a_learner_from_another_class(
    year, grade4, grade5, enrolments, types, today
):
    """BR-ATT-003: a mark must belong to the register being taken."""
    from apps.learners.models import Enrolment, Learner

    outsider = Learner.objects.create(
        admission_no="ADM-OUT", first_name="Out", last_name="Sider", gender="male"
    )
    other = Enrolment.objects.create(
        learner=outsider, academic_year=year, class_section=grade5
    )

    with pytest.raises(attendance_service.AttendanceError) as exc:
        attendance_service.mark_learner_register(
            academic_year=year,
            class_section=grade4,
            date=today,
            entries=entries_for([other], types["present"]),
        )
    assert exc.value.code == "enrolment_not_in_class"


# ---------------------------------------------------------------- BR-ATT-004


@pytest.mark.django_db
def test_mark_whole_class_as_holiday(year, grade4, enrolments, types, today):
    """
    BR-ATT-004. Legacy hardcoded attendence_type_id = 5; here the semantic
    `holiday` code is resolved.
    """
    result = attendance_service.mark_class_holiday(
        academic_year=year, class_section=grade4, date=today, remark="Public holiday"
    )
    assert result["created"] == 3
    assert (
        LearnerAttendance.objects.filter(attendance_type=types["holiday"]).count() == 3
    )
    # A holiday is not an absence — nobody gets notified.
    assert result["newly_absent"] == []


# ---------------------------------------------------------------- BR-ATT-005


@pytest.mark.django_db
def test_attendance_rate_excludes_holidays(year, grade4, enrolments, types, today):
    """
    BR-ATT-005 (Improve). A school closure is not a learner's absence. Legacy had
    no notion of a rate at all — `count_attendance_obj` only counted rows per type.
    """
    enrolment = enrolments[0]
    day = today

    for attendance_type in (types["present"], types["present"], types["absent"], types["holiday"]):
        LearnerAttendance.objects.create(
            enrolment=enrolment, date=day, attendance_type=attendance_type
        )
        day -= timedelta(days=1)

    summary = attendance_service.learner_attendance_summary(enrolment=enrolment)

    assert summary["days_recorded"] == 4
    assert summary["days_counted"] == 3      # the holiday is excluded
    assert summary["days_present"] == 2
    assert summary["attendance_rate"] == pytest.approx(66.67, abs=0.01)


@pytest.mark.django_db
def test_attendance_rate_is_none_without_countable_days(enrolments, types, today):
    enrolment = enrolments[0]
    LearnerAttendance.objects.create(
        enrolment=enrolment, date=today, attendance_type=types["holiday"]
    )
    summary = attendance_service.learner_attendance_summary(enrolment=enrolment)
    assert summary["attendance_rate"] is None


# ---------------------------------------------------------------- BR-ATT-006


@pytest.mark.django_db
def test_newly_absent_learners_are_reported(year, grade4, enrolments, types, today):
    """BR-ATT-006 — the list guardians would be notified from."""
    result = attendance_service.mark_learner_register(
        academic_year=year,
        class_section=grade4,
        date=today,
        entries=[
            {"enrolment": enrolments[0].pk, "attendance_type": types["absent"].pk},
            {"enrolment": enrolments[1].pk, "attendance_type": types["present"].pk},
            {"enrolment": enrolments[2].pk, "attendance_type": types["present"].pk},
        ],
    )
    assert result["newly_absent"] == [enrolments[0].pk]


@pytest.mark.django_db
def test_correcting_present_to_absent_reports_the_absence(
    year, grade4, enrolments, types, today
):
    """
    BR-ATT-006 (Improve) — the behavioural fix.

    Legacy collected absentees only inside the INSERT branch. If a teacher first
    marked a learner present and then corrected it to absent, the guardian was
    never notified.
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
def test_already_absent_learner_is_not_reported_twice(
    year, grade4, enrolments, types, today
):
    """Re-saving an unchanged register must not re-notify."""
    marks = [{"enrolment": enrolments[0].pk, "attendance_type": types["absent"].pk}]
    attendance_service.mark_learner_register(
        academic_year=year, class_section=grade4, date=today, entries=marks
    )
    again = attendance_service.mark_learner_register(
        academic_year=year, class_section=grade4, date=today, entries=marks
    )
    assert again["newly_absent"] == []


# ---------------------------------------------------------------- BR-ATT-007


@pytest.mark.django_db
def test_cannot_take_a_register_for_a_future_date(
    year, grade4, enrolments, types, today
):
    """BR-ATT-007 (Improve): legacy accepted any date the form supplied."""
    with pytest.raises(attendance_service.AttendanceError) as exc:
        attendance_service.mark_learner_register(
            academic_year=year,
            class_section=grade4,
            date=today + timedelta(days=1),
            entries=entries_for(enrolments, types["present"]),
        )
    assert exc.value.code == "future_date"


# -------------------------------------------------------------------- register


@pytest.mark.django_db
def test_register_lists_every_enrolled_learner_marked_or_not(
    year, grade4, enrolments, types, today
):
    LearnerAttendance.objects.create(
        enrolment=enrolments[0], date=today, attendance_type=types["present"]
    )
    rows = attendance_service.class_register(
        academic_year=year, class_section=grade4, date=today
    )
    assert len(rows) == 3
    assert rows[0]["mark"] is not None
    assert rows[1]["mark"] is None


@pytest.mark.django_db
def test_register_excludes_withdrawn_learners(year, grade4, enrolments, learners, today):
    from apps.learners.services import admission_service

    admission_service.set_learner_active(learner=learners[0], is_active=False)
    rows = attendance_service.class_register(
        academic_year=year, class_section=grade4, date=today
    )
    assert len(rows) == 2


@pytest.mark.django_db
def test_register_is_ordered_by_roll_number(year, grade4, enrolments, today):
    rows = attendance_service.class_register(
        academic_year=year, class_section=grade4, date=today
    )
    assert [r["enrolment"].roll_no for r in rows] == ["01", "02", "03"]


# ---------------------------------------------------------------------- staff


@pytest.mark.django_db
def test_staff_can_only_be_marked_once_per_day(staff_member, types, today):
    StaffAttendance.objects.create(
        staff=staff_member, date=today, attendance_type=types["present"]
    )
    with pytest.raises(IntegrityError):
        StaffAttendance.objects.create(
            staff=staff_member, date=today, attendance_type=types["absent"]
        )


@pytest.mark.django_db
def test_staff_register_upserts(staff_member, types, today):
    entries = [{"staff": staff_member.pk, "attendance_type": types["present"].pk}]
    first = attendance_service.mark_staff_register(date=today, entries=entries)
    second = attendance_service.mark_staff_register(
        date=today,
        entries=[{"staff": staff_member.pk, "attendance_type": types["absent"].pk}],
    )
    assert first["created"] == 1
    assert second["updated"] == 1
    assert StaffAttendance.objects.count() == 1


# --------------------------------------------------------------------- report


@pytest.mark.django_db
def test_class_attendance_summary(year, grade4, enrolments, types, today):
    attendance_service.mark_learner_register(
        academic_year=year,
        class_section=grade4,
        date=today,
        entries=[
            {"enrolment": enrolments[0].pk, "attendance_type": types["absent"].pk},
            {"enrolment": enrolments[1].pk, "attendance_type": types["present"].pk},
            {"enrolment": enrolments[2].pk, "attendance_type": types["present"].pk},
        ],
    )
    rows = attendance_service.class_attendance_summary(
        academic_year=year,
        class_section=grade4,
        date_from=today - timedelta(days=1),
        date_to=today,
    )
    assert len(rows) == 1
    assert rows[0]["total"] == 3
    assert rows[0]["absent"] == 1
    assert rows[0]["present"] == 2
