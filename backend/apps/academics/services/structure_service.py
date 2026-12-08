"""
Academic structure business rules.

BR-ACAD-002  A class level is created together with at least one section, atomically.
BR-ACAD-003  Removing a class level removes its class-sections.
BR-ACAD-011  A class-section in use (allocations, class teachers, enrolments,
             exams, homework, downloads, anything that points at it) cannot be
             removed.
BR-ACAD-009  Teachers see only the class-sections they are attached to, in the
             current academic year unless another year is named.
"""

from django.db import transaction
from django.db.models import Q

from apps.academics.models import (
    ClassLevel,
    ClassSection,
    ClassTeacher,
    Section,
    SubjectAllocation,
)


class AcademicStructureError(Exception):
    """Business-rule violation. `code` drives the API response."""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


@transaction.atomic
def create_class_level(*, name, sequence=0, section_ids, user=None):
    """
    BR-ACAD-002: legacy `Classsection_model::add()` inserted the class and its
    sections inside one transaction, and the controller required `sections[]`.
    A class level with no sections has nothing to enrol into, so we keep the rule.
    """
    if not section_ids:
        raise AcademicStructureError(
            "sections_required", "Select at least one section for this class level."
        )

    sections = list(Section.objects.filter(id__in=section_ids))
    if len(sections) != len(set(section_ids)):
        raise AcademicStructureError("unknown_section", "One or more sections do not exist.")

    class_level = ClassLevel.objects.create(
        name=name, sequence=sequence, created_by=user, updated_by=user
    )
    ClassSection.objects.bulk_create(
        [
            ClassSection(
                class_level=class_level, section=section, created_by=user, updated_by=user
            )
            for section in sections
        ]
    )
    return class_level


@transaction.atomic
def set_class_level_sections(*, class_level, section_ids, user=None):
    """
    Reconcile a class level's sections.

    Adding is free. Removing is refused when the class-section is already in use,
    because the legacy system had no foreign keys and would have orphaned the
    allocations and (later) enrolments pointing at it.
    """
    if not section_ids:
        raise AcademicStructureError(
            "sections_required", "A class level must keep at least one section."
        )

    wanted = set(section_ids)
    existing = {cs.section_id: cs for cs in class_level.class_sections.all()}

    for section_id, class_section in existing.items():
        if section_id not in wanted:
            _assert_class_section_unused(class_section)
            class_section.delete()

    to_add = wanted - set(existing)
    if to_add:
        sections = list(Section.objects.filter(id__in=to_add))
        if len(sections) != len(to_add):
            raise AcademicStructureError(
                "unknown_section", "One or more sections do not exist."
            )
        ClassSection.objects.bulk_create(
            [
                ClassSection(
                    class_level=class_level,
                    section=section,
                    created_by=user,
                    updated_by=user,
                )
                for section in sections
            ]
        )

    return class_level


def _assert_class_section_unused(class_section):
    """
    BR-ACAD-011. Refuse while anything points at the class-section.

    Checking only allocations and class teachers let a class with pupils reach
    the database, which refused it (a server error), and let one with
    downloads through, which deleted them with it. Every relation is checked,
    so a module added later is covered too.
    """
    if SubjectAllocation.objects.filter(class_section=class_section).exists():
        raise AcademicStructureError(
            "class_section_in_use",
            f"{class_section} has subject allocations and cannot be removed.",
        )
    if ClassTeacher.objects.filter(class_section=class_section).exists():
        raise AcademicStructureError(
            "class_section_in_use",
            f"{class_section} has a class teacher assigned and cannot be removed.",
        )
    for relation in class_section._meta.related_objects:
        if relation.one_to_many or relation.one_to_one:
            if relation.related_model._default_manager.filter(
                **{relation.field.name: class_section}
            ).exists():
                raise AcademicStructureError(
                    "class_section_in_use",
                    f"{class_section} still has "
                    f"{relation.related_model._meta.verbose_name_plural} and "
                    "cannot be removed.",
                )
        elif relation.many_to_many:
            if getattr(class_section, relation.get_accessor_name()).exists():
                raise AcademicStructureError(
                    "class_section_in_use",
                    f"{class_section} is still linked to "
                    f"{relation.related_model._meta.verbose_name_plural} and "
                    "cannot be removed.",
                )


@transaction.atomic
def delete_class_level(class_level):
    """
    BR-ACAD-003: legacy removed the class row then manually deleted its
    class_sections. Here the cascade is a real FK, but we still refuse when any
    class-section is in use rather than destroying allocations.
    """
    for class_section in class_level.class_sections.all():
        _assert_class_section_unused(class_section)
    class_level.delete()


def own_class_sections(user, academic_year=None):
    """
    The class-sections a user is personally attached to — as subject teacher or
    as class teacher.

    BR-ACAD-009 (Improve). Legacy `Class_model::get()` decided this by hardcoding
    `role_id == 2` plus a `class_teacher == 'yes'` flag, so the behaviour was
    welded to one specific role id. Here the answer comes from the actual
    allocation data, so it is correct for any role — a head of department who
    also teaches, an admin covering a class, anyone.

    This is an explicit narrowing (`?mine=true`), not an implicit permission
    filter: access to the endpoint at all is governed by `academics.class_level`.
    """
    allocations = SubjectAllocation.objects.filter(teacher=user)
    class_teacher_of = ClassTeacher.objects.filter(teacher=user)
    if academic_year is None:
        # BR-ACAD-009. A section is reused every year, so "mine" means the
        # current year: having taught Grade 4 A last year does not make this
        # year's Grade 4 A (and its pupils' records) yours.
        allocations = allocations.filter(academic_year__is_current=True)
        class_teacher_of = class_teacher_of.filter(academic_year__is_current=True)
    else:
        allocations = allocations.filter(academic_year=academic_year)
        class_teacher_of = class_teacher_of.filter(academic_year=academic_year)

    return (
        ClassSection.objects.select_related("class_level", "section")
        .filter(
            Q(id__in=allocations.values("class_section_id"))
            | Q(id__in=class_teacher_of.values("class_section_id"))
        )
        .distinct()
    )
