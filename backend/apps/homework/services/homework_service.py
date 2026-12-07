"""
Homework assignment and evaluation.

BR-HW-001  Homework belongs to one academic year.
BR-HW-002  Due date cannot precede the assigned date.
BR-HW-003  One evaluation per learner per homework; re-evaluating corrects it.
BR-HW-005  Only learners enrolled in that class-section can be evaluated.
BR-HW-006  The subject must actually be allocated to that class-section that year,
           including after an edit; marked or submitted homework keeps its class.
BR-HW-007  A teacher sets, edits and marks homework only for a class and subject
           they are allocated; `approve` on homework evaluation covers any class.
BR-HW-008  Reviewing submissions follows the same rule.
"""

from django.db import transaction

from apps.academics.models import SubjectAllocation
from apps.homework.models import Homework, HomeworkEvaluation
from apps.learners.models import Enrolment


class HomeworkError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def may_manage(user, *, academic_year, class_section, subject) -> bool:
    """
    BR-HW-007/008. Whether this user may set, edit, mark or review homework
    for this class and subject in this year.
    """
    if user.is_superuser or user.has_module_action("homework.evaluation", "approve"):
        return True
    return SubjectAllocation.objects.filter(
        teacher=user,
        academic_year=academic_year,
        class_section=class_section,
        subject=subject,
        is_active=True,
    ).exists()


def check_edit(*, homework, changes):
    """
    BR-HW-006. An edit that moves homework to another year, class or subject
    must land on an allocated subject, and cannot move work already marked or
    submitted away from the learners who did it.
    """
    year = changes.get("academic_year", homework.academic_year)
    class_section = changes.get("class_section", homework.class_section)
    subject = changes.get("subject", homework.subject)
    moved = (
        year.pk != homework.academic_year_id
        or class_section.pk != homework.class_section_id
        or subject.pk != homework.subject_id
    )
    if not moved:
        return
    if not SubjectAllocation.objects.filter(
        academic_year=year, class_section=class_section, subject=subject
    ).exists():
        raise HomeworkError(
            "subject_not_allocated",
            f"{subject.name} is not allocated to {class_section} for {year.name}.",
        )
    if (year.pk != homework.academic_year_id or class_section.pk != homework.class_section_id) and (
        homework.evaluations.exists() or homework.submissions.exists()
    ):
        raise HomeworkError(
            "homework_has_work",
            "This homework has been marked or submitted, so it cannot move to "
            "another class or year. Set new homework instead.",
        )


@transaction.atomic
def assign_homework(
    *,
    academic_year,
    class_section,
    subject,
    title,
    due_on,
    assigned_on=None,
    description="",
    assigned_by=None,
    attachment=None,
    user=None,
):
    """
    BR-HW-006 (Improve). Legacy let any subject be attached to any class — the
    form simply listed every subject. Here the subject must be allocated to that
    class-section for that year, which is the same data the timetable uses.
    """
    if not SubjectAllocation.objects.filter(
        academic_year=academic_year, class_section=class_section, subject=subject
    ).exists():
        raise HomeworkError(
            "subject_not_allocated",
            f"{subject.name} is not allocated to {class_section} for {academic_year.name}.",
        )

    homework = Homework(
        academic_year=academic_year,
        class_section=class_section,
        subject=subject,
        title=title,
        description=description,
        due_on=due_on,
        assigned_by=assigned_by,
        created_by=user,
        updated_by=user,
    )
    if assigned_on:
        homework.assigned_on = assigned_on
    if attachment:
        homework.attachment = attachment

    # BR-HW-002 — surfaces as a field error rather than an IntegrityError.
    homework.full_clean(exclude=["created_by", "updated_by", "assigned_by", "attachment"])
    homework.save()
    return homework


def evaluation_sheet(homework):
    """
    Every learner who should be evaluated, with their outcome if recorded.

    BR-HW-001 (Improve) — this is where the legacy defect bit. `Homework_model`
    joined `student_session` on class_id + section_id with **no session filter**,
    so learners from every previous year in that class-section were listed.
    Scoped to the homework's own academic year here.
    """
    enrolments = (
        Enrolment.objects.filter(
            academic_year=homework.academic_year,
            class_section=homework.class_section,
            is_active=True,
            learner__is_active=True,
        )
        .select_related("learner")
        .order_by("roll_no", "learner__last_name", "learner__first_name")
    )

    existing = {
        row.enrolment_id: row
        for row in HomeworkEvaluation.objects.filter(homework=homework)
    }

    return [
        {"enrolment": enrolment, "evaluation": existing.get(enrolment.pk)}
        for enrolment in enrolments
    ]


@transaction.atomic
def record_evaluations(*, homework, entries, evaluated_by=None, user=None):
    """
    Save evaluations for a whole class in one call.

    `entries` is [{enrolment: <id>, status: <code>, remark: <str>}, ...].
    Re-recording corrects the existing row rather than adding a second
    (BR-HW-003 — legacy had no unique constraint).
    """
    valid_enrolment_ids = set(
        Enrolment.objects.filter(
            academic_year=homework.academic_year,
            class_section=homework.class_section,
            is_active=True,
            # BR-HW-005: as on the sheet, a withdrawn learner is not marked.
            learner__is_active=True,
        ).values_list("id", flat=True)
    )

    created, updated = 0, 0

    for entry in entries:
        enrolment_id = entry["enrolment"]
        # BR-HW-005
        if enrolment_id not in valid_enrolment_ids:
            raise HomeworkError(
                "learner_not_in_class",
                "One or more learners are not enrolled in this class for this year.",
            )

        _, was_created = HomeworkEvaluation.objects.update_or_create(
            homework=homework,
            enrolment_id=enrolment_id,
            defaults={
                "status": entry["status"],
                "remark": entry.get("remark", ""),
                "evaluated_by": evaluated_by,
                "updated_by": user,
            },
        )
        created += 1 if was_created else 0
        updated += 0 if was_created else 1

    return {"created": created, "updated": updated}


def homework_report(*, academic_year, class_section=None, subject=None, date_from=None, date_to=None):
    """
    Per-homework completion rollup — the legacy `homework_report` screen.

    Counts are computed from evaluations, so a learner evaluated twice cannot
    inflate them: BR-HW-003 makes that impossible.
    """
    homework_qs = Homework.objects.filter(
        academic_year=academic_year, is_active=True
    ).select_related("class_section__class_level", "class_section__section", "subject")

    if class_section:
        homework_qs = homework_qs.filter(class_section=class_section)
    if subject:
        homework_qs = homework_qs.filter(subject=subject)
    if date_from:
        homework_qs = homework_qs.filter(assigned_on__gte=date_from)
    if date_to:
        homework_qs = homework_qs.filter(assigned_on__lte=date_to)

    rows = []
    for homework in homework_qs:
        evaluations = HomeworkEvaluation.objects.filter(homework=homework)
        total_expected = Enrolment.objects.filter(
            academic_year=homework.academic_year,
            class_section=homework.class_section,
            is_active=True,
        ).count()
        evaluated = evaluations.count()
        complete = evaluations.filter(status="complete").count()

        rows.append(
            {
                "homework": homework.pk,
                "title": homework.title,
                "class_section": str(homework.class_section),
                "subject": homework.subject.name,
                "assigned_on": homework.assigned_on,
                "due_on": homework.due_on,
                "expected": total_expected,
                "evaluated": evaluated,
                "complete": complete,
                "completion_rate": (
                    round(complete / evaluated * 100, 2) if evaluated else None
                ),
            }
        )
    return rows
