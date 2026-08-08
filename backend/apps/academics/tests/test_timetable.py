"""
Timetable rules — BR-ACAD-008, 012..015.

These are the clearest Improve decisions in this module: the legacy system
performed NO clash validation at all (admin/Timetable.php has no clash/overlap/
conflict check), and stored times as varchar(50) so they could not even be
compared. Every test here asserts the NEW intended behaviour.
"""

from datetime import time

import pytest
from django.db.utils import IntegrityError

from apps.academics.models import SubjectAllocation, Subject, TimetableSlot
from apps.academics.services import timetable_service


@pytest.fixture
def allocation(class_section, subject, teacher, year):
    return SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )


def make_slot(allocation, day=1, start=(8, 0), end=(9, 0), room="R1"):
    return TimetableSlot.objects.create(
        allocation=allocation,
        day_of_week=day,
        start_time=time(*start),
        end_time=time(*end),
        room=room,
    )


# ---------------------------------------------------------------- BR-ACAD-012


@pytest.mark.django_db
def test_slot_must_end_after_it_starts(allocation):
    with pytest.raises(IntegrityError):
        TimetableSlot.objects.create(
            allocation=allocation,
            day_of_week=1,
            start_time=time(10, 0),
            end_time=time(9, 0),
        )


@pytest.mark.django_db
def test_service_rejects_inverted_time_range(allocation):
    with pytest.raises(timetable_service.TimetableClash) as exc:
        timetable_service.assert_no_clash(
            allocation=allocation,
            day_of_week=1,
            start_time=time(10, 0),
            end_time=time(9, 0),
        )
    assert exc.value.kind == "invalid_range"


# ---------------------------------------------------------------- BR-ACAD-013


@pytest.mark.django_db
def test_teacher_cannot_be_double_booked(
    allocation, class_level, teacher, year, db
):
    """BR-ACAD-013: the legacy system allowed this silently."""
    make_slot(allocation, day=1, start=(8, 0), end=(9, 0))

    other_section = class_level.class_sections.last()
    other_subject = Subject.objects.create(name="SHONA", code="SHN")
    second = SubjectAllocation.objects.create(
        academic_year=year,
        class_section=other_section,
        subject=other_subject,
        teacher=teacher,  # same teacher
    )

    with pytest.raises(timetable_service.TimetableClash) as exc:
        timetable_service.assert_no_clash(
            allocation=second,
            day_of_week=1,
            start_time=time(8, 30),
            end_time=time(9, 30),
            room="R9",
        )
    assert exc.value.kind == "teacher_busy"


# ---------------------------------------------------------------- BR-ACAD-014


@pytest.mark.django_db
def test_class_section_cannot_have_two_lessons_at_once(
    allocation, class_section, other_teacher, year, db
):
    make_slot(allocation, day=2, start=(10, 0), end=(11, 0))

    other_subject = Subject.objects.create(name="ENGLISH", code="ENG")
    second = SubjectAllocation.objects.create(
        academic_year=year,
        class_section=class_section,  # same class-section
        subject=other_subject,
        teacher=other_teacher,
    )

    with pytest.raises(timetable_service.TimetableClash) as exc:
        timetable_service.assert_no_clash(
            allocation=second,
            day_of_week=2,
            start_time=time(10, 30),
            end_time=time(11, 30),
            room="R2",
        )
    assert exc.value.kind == "class_section_busy"


# ---------------------------------------------------------------- BR-ACAD-015


@pytest.mark.django_db
def test_room_cannot_host_two_lessons_at_once(
    allocation, class_level, other_teacher, year, db
):
    make_slot(allocation, day=3, start=(8, 0), end=(9, 0), room="LAB1")

    other_section = class_level.class_sections.last()
    other_subject = Subject.objects.create(name="ICT", code="ICT")
    second = SubjectAllocation.objects.create(
        academic_year=year,
        class_section=other_section,
        subject=other_subject,
        teacher=other_teacher,
    )

    with pytest.raises(timetable_service.TimetableClash) as exc:
        timetable_service.assert_no_clash(
            allocation=second,
            day_of_week=3,
            start_time=time(8, 30),
            end_time=time(9, 30),
            room="lab1",  # case-insensitive
        )
    assert exc.value.kind == "room_busy"


@pytest.mark.django_db
def test_blank_room_is_not_tracked_for_clashes(
    allocation, class_level, other_teacher, year, db
):
    make_slot(allocation, day=4, start=(8, 0), end=(9, 0), room="")

    other_section = class_level.class_sections.last()
    other_subject = Subject.objects.create(name="ART", code="ART")
    second = SubjectAllocation.objects.create(
        academic_year=year,
        class_section=other_section,
        subject=other_subject,
        teacher=other_teacher,
    )
    # No room, different teacher, different section — no clash.
    timetable_service.assert_no_clash(
        allocation=second,
        day_of_week=4,
        start_time=time(8, 30),
        end_time=time(9, 30),
        room="",
    )


# ------------------------------------------------------------------- adjacency


@pytest.mark.django_db
def test_back_to_back_lessons_do_not_clash(allocation):
    make_slot(allocation, day=5, start=(8, 0), end=(9, 0), room="R1")
    # Ends at 09:00, next starts at 09:00 — legal.
    timetable_service.assert_no_clash(
        allocation=allocation,
        day_of_week=5,
        start_time=(time(9, 0)),
        end_time=time(10, 0),
        room="R1",
    )


@pytest.mark.django_db
def test_same_time_on_a_different_day_does_not_clash(allocation):
    make_slot(allocation, day=1, start=(8, 0), end=(9, 0), room="R1")
    timetable_service.assert_no_clash(
        allocation=allocation,
        day_of_week=2,
        start_time=time(8, 0),
        end_time=time(9, 0),
        room="R1",
    )


@pytest.mark.django_db
def test_editing_a_slot_does_not_clash_with_itself(allocation):
    slot = make_slot(allocation, day=1, start=(8, 0), end=(9, 0), room="R1")
    timetable_service.assert_no_clash(
        allocation=allocation,
        day_of_week=1,
        start_time=time(8, 15),
        end_time=time(9, 15),
        room="R1",
        exclude_pk=slot.pk,
    )


@pytest.mark.django_db
def test_clash_check_is_scoped_to_the_academic_year(
    allocation, class_section, subject, teacher, db
):
    """A timetable from a previous year is history, not a constraint."""
    from datetime import date

    from apps.schoolsettings.models import AcademicYear

    make_slot(allocation, day=1, start=(8, 0), end=(9, 0), room="R1")

    past = AcademicYear.objects.create(
        name="2025", start_date=date(2025, 1, 6), end_date=date(2025, 12, 5)
    )
    past_allocation = SubjectAllocation.objects.create(
        academic_year=past, class_section=class_section, subject=subject, teacher=teacher
    )
    timetable_service.assert_no_clash(
        allocation=past_allocation,
        day_of_week=1,
        start_time=time(8, 0),
        end_time=time(9, 0),
        room="R1",
    )


# ------------------------------------------------------------------ grid reads


@pytest.mark.django_db
def test_teacher_week_returns_ordered_slots(allocation, teacher, year):
    make_slot(allocation, day=3, start=(11, 0), end=(12, 0), room="R3")
    make_slot(allocation, day=1, start=(8, 0), end=(9, 0), room="R1")

    week = list(timetable_service.teacher_week(teacher, year))
    assert [s.day_of_week for s in week] == [1, 3]


@pytest.mark.django_db
def test_class_section_week_returns_ordered_slots(allocation, class_section, year):
    make_slot(allocation, day=2, start=(14, 0), end=(15, 0), room="R2")
    make_slot(allocation, day=2, start=(9, 0), end=(10, 0), room="R2")

    week = list(timetable_service.class_section_week(class_section, year))
    assert [s.start_time.hour for s in week] == [9, 14]
