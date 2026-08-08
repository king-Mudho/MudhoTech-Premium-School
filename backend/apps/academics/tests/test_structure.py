"""
Academic structure business rules — BR-ACAD-001..011.

Each test names the rule it covers. Where the behaviour deliberately differs
from the legacy system, the test asserts the recorded decision, not legacy
behaviour (Protocol Step 7).
"""

import pytest
from django.db.utils import IntegrityError

from apps.academics.models import ClassLevel, ClassSection, ClassTeacher, Section, Subject, SubjectAllocation
from apps.academics.services import structure_service


# ------------------------------------------------------------ BR-ACAD-001/004


@pytest.mark.django_db
def test_class_level_name_is_unique(db):
    """BR-ACAD-001 (Preserve): legacy enforced this via the class_exists validator."""
    ClassLevel.objects.create(name="Grade 1")
    with pytest.raises(IntegrityError):
        ClassLevel.objects.create(name="Grade 1")


@pytest.mark.django_db
def test_section_name_is_unique(db):
    """
    BR-ACAD-004 (Improve): legacy validated class-name uniqueness but NOT
    section-name uniqueness, so duplicate sections were possible.
    """
    Section.objects.create(name="A")
    with pytest.raises(IntegrityError):
        Section.objects.create(name="A")


@pytest.mark.django_db
def test_class_section_pair_is_unique(class_level, sections):
    """Legacy checked this in PHP (Classsection_model::check_data_exists)."""
    with pytest.raises(IntegrityError):
        ClassSection.objects.create(class_level=class_level, section=sections[0])


# ---------------------------------------------------------------- BR-ACAD-002


@pytest.mark.django_db
def test_create_class_level_requires_at_least_one_section(sections):
    """BR-ACAD-002 (Preserve): the legacy form required sections[]."""
    with pytest.raises(structure_service.AcademicStructureError) as exc:
        structure_service.create_class_level(name="Grade 7", section_ids=[])
    assert exc.value.code == "sections_required"


@pytest.mark.django_db
def test_create_class_level_creates_sections_atomically(sections):
    level = structure_service.create_class_level(
        name="Grade 7", sequence=7, section_ids=[s.id for s in sections]
    )
    assert level.class_sections.count() == 2


@pytest.mark.django_db
def test_create_class_level_rolls_back_on_unknown_section(sections):
    with pytest.raises(structure_service.AcademicStructureError):
        structure_service.create_class_level(
            name="Grade 8", section_ids=[sections[0].id, 99999]
        )
    assert not ClassLevel.objects.filter(name="Grade 8").exists()


# ------------------------------------------------------------ BR-ACAD-003/011


@pytest.mark.django_db
def test_deleting_class_level_cascades_class_sections(class_level):
    """BR-ACAD-003: legacy deleted class_sections by hand (no FKs existed)."""
    structure_service.delete_class_level(class_level)
    assert ClassSection.objects.count() == 0


@pytest.mark.django_db
def test_class_level_in_use_cannot_be_deleted(class_level, class_section, subject, teacher, year):
    """BR-ACAD-011 (Improve): legacy would have orphaned the allocation."""
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    with pytest.raises(structure_service.AcademicStructureError) as exc:
        structure_service.delete_class_level(class_level)
    assert exc.value.code == "class_section_in_use"


@pytest.mark.django_db
def test_removing_a_used_section_from_a_class_is_refused(
    class_level, class_section, subject, teacher, year, sections
):
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    keep_only_other = [s.id for s in sections if s.id != class_section.section_id]
    with pytest.raises(structure_service.AcademicStructureError) as exc:
        structure_service.set_class_level_sections(
            class_level=class_level, section_ids=keep_only_other
        )
    assert exc.value.code == "class_section_in_use"


@pytest.mark.django_db
def test_unused_section_can_be_removed_from_a_class(class_level, sections):
    keep = [sections[0].id]
    structure_service.set_class_level_sections(class_level=class_level, section_ids=keep)
    assert class_level.class_sections.count() == 1


@pytest.mark.django_db
def test_class_level_must_keep_a_section(class_level):
    with pytest.raises(structure_service.AcademicStructureError) as exc:
        structure_service.set_class_level_sections(class_level=class_level, section_ids=[])
    assert exc.value.code == "sections_required"


# ---------------------------------------------------------------- BR-ACAD-005


@pytest.mark.django_db
def test_subject_code_unique_when_present(db):
    """BR-ACAD-005 (Improve): legacy `code` was neither unique nor required."""
    Subject.objects.create(name="ENGLISH", code="ENG")
    with pytest.raises(IntegrityError):
        Subject.objects.create(name="ENGLISH LITERATURE", code="ENG")


@pytest.mark.django_db
def test_blank_subject_codes_do_not_collide(db):
    """Legacy production data has several subjects with an empty code."""
    Subject.objects.create(name="SCIENCE AND TECHNOLOGY", code="")
    Subject.objects.create(name="AGRICULTURE", code="")
    assert Subject.objects.filter(code="").count() == 2


# ------------------------------------------------------------ BR-ACAD-006/007


@pytest.mark.django_db
def test_subject_allocated_once_per_class_section_per_year(
    class_section, subject, teacher, other_teacher, year
):
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )
    with pytest.raises(IntegrityError):
        SubjectAllocation.objects.create(
            academic_year=year,
            class_section=class_section,
            subject=subject,
            teacher=other_teacher,
        )


@pytest.mark.django_db
def test_class_teacher_is_year_scoped(class_section, teacher, year, db):
    """
    BR-ACAD-007 (Improve).

    The legacy `class_teacher` table had only class_id/staff_id/section_id — no
    session column — so an assignment silently persisted into every future year,
    even though subject allocation *was* session-scoped.
    """
    from apps.schoolsettings.models import AcademicYear
    from datetime import date

    next_year = AcademicYear.objects.create(
        name="2027", start_date=date(2027, 1, 4), end_date=date(2027, 12, 3)
    )

    ClassTeacher.objects.create(
        academic_year=year, class_section=class_section, teacher=teacher
    )
    # The same teacher can be assigned again in a different year — and, crucially,
    # is NOT automatically the class teacher there.
    assert ClassTeacher.objects.filter(academic_year=next_year).count() == 0

    ClassTeacher.objects.create(
        academic_year=next_year, class_section=class_section, teacher=teacher
    )
    assert ClassTeacher.objects.count() == 2


@pytest.mark.django_db
def test_only_one_primary_class_teacher_per_class_section_per_year(
    class_section, teacher, other_teacher, year
):
    ClassTeacher.objects.create(
        academic_year=year, class_section=class_section, teacher=teacher, is_primary=True
    )
    with pytest.raises(IntegrityError):
        ClassTeacher.objects.create(
            academic_year=year,
            class_section=class_section,
            teacher=other_teacher,
            is_primary=True,
        )


# ---------------------------------------------------------------- BR-ACAD-009


@pytest.mark.django_db
def test_teacher_sees_only_their_own_class_sections(
    class_level, class_section, subject, teacher, other_teacher, year
):
    """
    BR-ACAD-009 (Improve).

    Legacy `Class_model::get()` hardcoded `role_id == 2` to decide this. Here it
    is driven by the permission the user actually holds.
    """
    SubjectAllocation.objects.create(
        academic_year=year, class_section=class_section, subject=subject, teacher=teacher
    )

    visible = structure_service.own_class_sections(teacher)
    assert list(visible) == [class_section]

    # A teacher with no allocations sees nothing.
    assert structure_service.own_class_sections(other_teacher).count() == 0


@pytest.mark.django_db
def test_class_teacher_role_also_grants_visibility(class_section, teacher, year):
    ClassTeacher.objects.create(
        academic_year=year, class_section=class_section, teacher=teacher
    )
    assert list(structure_service.own_class_sections(teacher)) == [class_section]


@pytest.mark.django_db
def test_own_class_sections_is_a_narrowing_not_a_permission_check(
    class_level, seeded, db
):
    """
    An admin with full permissions still has no *personal* class-sections —
    `own_class_sections` answers "what am I attached to", not "what may I see".
    Endpoint access is governed separately by `academics.class_level`.
    """
    from apps.accounts.models import Role, User

    admin = User.objects.create_user(username="admin2", password="x")
    admin.roles.add(Role.objects.get(code="admin"))
    assert structure_service.own_class_sections(admin).count() == 0


# ---------------------------------------------------------------- BR-ACAD-010


@pytest.mark.django_db
def test_class_levels_order_by_sequence_not_insertion(db, sections):
    """
    BR-ACAD-010 (Improve): legacy `classes` had no ordering column and listed by
    id, so "Grade 10" could appear before "Grade 2".
    """
    ClassLevel.objects.create(name="Grade 10", sequence=10)
    ClassLevel.objects.create(name="Grade 2", sequence=2)
    assert [c.name for c in ClassLevel.objects.all()] == ["Grade 2", "Grade 10"]
