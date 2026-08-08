"""
Functional parity — Protocol Step 7.

Parity here is measured against the **recorded decision** for each rule
(docs/TRACEABILITY.md), not against blind legacy replication. The legacy
Academic Structure module contains defects that would be actively harmful to
reproduce, so each test below states which it is:

  PRESERVE  — new behaviour must match legacy
  IMPROVE   — legacy was wrong/absent; new behaviour is the intended replacement

Legacy sources re-read during Step 1:
  mks/application/controllers/Classes.php
  mks/application/controllers/Sections.php
  mks/application/controllers/admin/Timetable.php
  mks/application/models/Class_model.php
  mks/application/models/Classsection_model.php
"""

from datetime import time

import pytest
from django.db import transaction
from django.db.utils import IntegrityError

from apps.academics.models import (
    ClassLevel,
    ClassSection,
    Section,
    Subject,
    SubjectAllocation,
    TimetableSlot,
)
from apps.academics.services import structure_service, timetable_service


# =============================================================== PRESERVE


@pytest.mark.django_db
def test_parity_class_name_uniqueness_preserved(db):
    """
    PRESERVE — BR-ACAD-001.
    Legacy: Class_model::class_exists() rejected a duplicate class name with
    "Record already exists". New: same outcome, enforced by the database.
    """
    ClassLevel.objects.create(name="Grade 1")
    with pytest.raises(IntegrityError):
        ClassLevel.objects.create(name="Grade 1")


@pytest.mark.django_db
def test_parity_class_requires_sections_preserved(sections):
    """
    PRESERVE — BR-ACAD-002.
    Legacy: Classes.php set a required rule on `sections[]`, and
    Classsection_model::add() inserted class + sections in one transaction.
    New: same requirement, same atomicity.
    """
    with pytest.raises(structure_service.AcademicStructureError):
        structure_service.create_class_level(name="Grade 3", section_ids=[])

    level = structure_service.create_class_level(
        name="Grade 3", section_ids=[sections[0].id]
    )
    assert level.class_sections.count() == 1


@pytest.mark.django_db
def test_parity_class_delete_removes_class_sections_preserved(class_level):
    """
    PRESERVE — BR-ACAD-003.
    Legacy: Class_model::remove() deleted the class then its class_sections
    inside a transaction, because no foreign keys existed. New: real FK cascade,
    same observable outcome.
    """
    structure_service.delete_class_level(class_level)
    assert ClassSection.objects.count() == 0


@pytest.mark.django_db
def test_parity_duplicate_class_section_pair_rejected_preserved(class_level, sections):
    """
    PRESERVE.
    Legacy: Classsection_model::check_data_exists() blocked a duplicate
    class_id/section_id pair in PHP. New: database constraint.
    """
    with pytest.raises(IntegrityError):
        ClassSection.objects.create(class_level=class_level, section=sections[0])


@pytest.mark.django_db
def test_parity_subject_allocation_is_year_scoped_preserved(
    class_section, subject, teacher, year, db
):
    """
    PRESERVE — BR-ACAD-006.
    Legacy: `teacher_subjects` carried session_id, so allocation was per academic
    session. New: same, scoped to AcademicYear.
    """
    from datetime import date

    from apps.schoolsettings.models import AcademicYear

    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    next_year = AcademicYear.objects.create(
        name="2027", start_date=date(2027, 1, 4), end_date=date(2027, 12, 3)
    )
    # The same subject/class pair is allowed again in a different year.
    SubjectAllocation.objects.create(
        academic_year=next_year,
        class_section=class_section,
        subject=subject,
        teacher=teacher,
    )
    assert SubjectAllocation.objects.count() == 2


@pytest.mark.django_db
def test_parity_teacher_sees_only_their_own_classes_preserved(
    class_section, subject, teacher, other_teacher, year
):
    """
    PRESERVE (intent) / IMPROVE (mechanism) — BR-ACAD-009.

    Legacy: Class_model::get() returned only a teacher's own classes, but decided
    this by hardcoding `role_id == 2` and a `class_teacher == 'yes'` flag.
    New: the same user-facing outcome, driven by allocation data instead of a
    hardcoded role id — so it is also correct for any other role that teaches.
    """
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    assert list(structure_service.own_class_sections(teacher)) == [class_section]
    assert structure_service.own_class_sections(other_teacher).count() == 0


# ================================================================ IMPROVE


@pytest.mark.django_db
def test_parity_section_uniqueness_is_new(db):
    """
    IMPROVE — BR-ACAD-004.
    Legacy: Sections.php validated only `required` — duplicate section names were
    accepted. New: rejected. Deliberate departure.
    """
    Section.objects.create(name="A")
    with pytest.raises(IntegrityError):
        Section.objects.create(name="A")


@pytest.mark.django_db
def test_parity_subject_code_uniqueness_is_new(db):
    """
    IMPROVE — BR-ACAD-005.
    Legacy: `subjects.code` was a plain varchar; production data contains
    duplicates and blanks. New: unique when supplied, still optional.
    """
    Subject.objects.create(name="ENGLISH", code="ENG")

    # The failed insert must be isolated, or it poisons the surrounding
    # transaction and the assertions after it cannot run.
    with transaction.atomic():
        with pytest.raises(IntegrityError):
            Subject.objects.create(name="ENG LIT", code="ENG")

    # Blank codes remain permitted, matching real legacy data.
    Subject.objects.create(name="SCIENCE AND TECHNOLOGY", code="")
    Subject.objects.create(name="AGRICULTURE", code="")
    assert Subject.objects.filter(code="").count() == 2


@pytest.mark.django_db
def test_parity_class_teacher_year_scoping_is_new(class_section, teacher, year, db):
    """
    IMPROVE — BR-ACAD-007.
    Legacy: `class_teacher` had columns (id, class_id, staff_id, section_id) and
    NO session column, so an assignment leaked into every subsequent year.
    New: year-scoped, consistent with subject allocation.
    """
    from apps.academics.models import ClassTeacher

    ClassTeacher.objects.create(
        academic_year=year, class_section=class_section, teacher=teacher
    )
    assert ClassTeacher.objects.filter(academic_year=year).count() == 1
    # Nothing exists for any other year until explicitly assigned.
    assert ClassTeacher.objects.exclude(academic_year=year).count() == 0


@pytest.mark.django_db
def test_parity_timetable_clash_detection_is_new(
    class_section, class_level, subject, teacher, year
):
    """
    IMPROVE — BR-ACAD-008 / 013.

    Legacy: admin/Timetable.php contained no clash, overlap or conflict check of
    any kind (verified by grep during Step 1), and `timetables.start_time` /
    `end_time` were varchar(50) so times could not even be compared. The same
    teacher could be booked into two rooms simultaneously.

    New: rejected. This test asserts the DEPARTURE from legacy behaviour.
    """
    first = SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    TimetableSlot.objects.create(
        allocation=first,
        day_of_week=1,
        start_time=time(8, 0),
        end_time=time(9, 0),
        room="R1",
    )

    second = SubjectAllocation.objects.create(
        academic_year=year,
        class_section=class_level.class_sections.last(),
        subject=Subject.objects.create(name="SHONA", code="SHN"),
        teacher=teacher,
    )
    with pytest.raises(timetable_service.TimetableClash):
        timetable_service.assert_no_clash(
            allocation=second,
            day_of_week=1,
            start_time=time(8, 30),
            end_time=time(9, 30),
            room="R2",
        )


@pytest.mark.django_db
def test_parity_timetable_times_are_real_times_not_strings(class_section, subject, teacher, year):
    """
    IMPROVE — BR-ACAD-008.
    Legacy stored times as varchar(50). New: TimeField, so ordering and
    comparison work and an inverted range is rejected by the database.
    """
    allocation = SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    slot = TimetableSlot.objects.create(
        allocation=allocation,
        day_of_week=1,
        start_time=time(8, 0),
        end_time=time(9, 0),
    )
    assert isinstance(slot.start_time, time)

    with pytest.raises(IntegrityError):
        TimetableSlot.objects.create(
            allocation=allocation,
            day_of_week=2,
            start_time=time(10, 0),
            end_time=time(9, 0),
        )


@pytest.mark.django_db
def test_parity_class_ordering_is_new(db):
    """
    IMPROVE — BR-ACAD-010.
    Legacy: `classes` had no ordering column; Class_model::get() ordered by id,
    so display order followed insertion order. New: explicit sequence.
    """
    ClassLevel.objects.create(name="Grade 10", sequence=10)
    ClassLevel.objects.create(name="Grade 2", sequence=2)
    assert [c.name for c in ClassLevel.objects.all()] == ["Grade 2", "Grade 10"]


@pytest.mark.django_db
def test_parity_referential_integrity_is_new(
    class_level, class_section, subject, teacher, year
):
    """
    IMPROVE — BR-ACAD-011.
    Legacy had zero foreign keys across all 177 tables, so deleting a class left
    orphaned teacher_subjects rows pointing at a class_section that no longer
    existed. New: the delete is refused while anything references it.
    """
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    with pytest.raises(structure_service.AcademicStructureError):
        structure_service.delete_class_level(class_level)
    assert ClassLevel.objects.filter(pk=class_level.pk).exists()
