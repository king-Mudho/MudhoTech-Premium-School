"""
Enrolment and promotion.

BR-LRN-006  Enrolment places a learner in a class-section for one academic year.
BR-LRN-011  A learner is enrolled at most once per academic year.
BR-LRN-013  Promotion creates NEXT year's enrolment; it never edits the current one.
BR-LRN-014  Only active learners are promoted.
BR-LRN-015  Promotion is idempotent — re-running skips learners already enrolled.
"""

from django.db import transaction

from apps.learners.models import Enrolment, Learner


class EnrolmentError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


@transaction.atomic
def enrol(*, learner, academic_year, class_section, roll_no="", user=None):
    """BR-LRN-011: one enrolment per learner per year."""
    if Enrolment.objects.filter(learner=learner, academic_year=academic_year).exists():
        raise EnrolmentError(
            "already_enrolled",
            f"{learner.full_name} is already enrolled for {academic_year.name}.",
        )
    if not learner.is_active:
        raise EnrolmentError(
            "learner_inactive", f"{learner.full_name} is not an active learner."
        )

    return Enrolment.objects.create(
        learner=learner,
        academic_year=academic_year,
        class_section=class_section,
        roll_no=roll_no,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def transfer(*, enrolment, class_section, roll_no=None, user=None):
    """
    Move a learner to a different class-section within the SAME year.

    Legacy `admin/Stdtransfer.php` overwrote `student_session.class_id` /
    `section_id` in place. Preserved — a mid-year move is a correction to the
    current placement, not a new enrolment.
    """
    enrolment.class_section = class_section
    if roll_no is not None:
        enrolment.roll_no = roll_no
    enrolment.updated_by = user
    enrolment.save(
        update_fields=["class_section", "roll_no", "updated_by", "updated_at"]
    )
    return enrolment


@transaction.atomic
def promote(*, from_year, to_year, mapping, learner_ids=None, user=None):
    """
    Promote learners into the next academic year.

    `mapping` is {from_class_section_id: to_class_section_id}. Learners in a
    class-section absent from the mapping are left alone (e.g. a final year
    group that graduates).

    BR-LRN-013 (Improve). This is the highest-consequence operation in the
    module and legacy performed it as an in-place UPDATE of `student_session`,
    which destroyed the previous year's placement — so last year's class lists,
    and any report that joined through them, silently changed. Here promotion
    only ever INSERTS next year's enrolment; history is immutable.

    Returns a summary rather than raising on partial success, because a
    promotion run legitimately skips learners.
    """
    if from_year == to_year:
        raise EnrolmentError(
            "same_year", "Promotion source and target academic years must differ."
        )

    source = (
        Enrolment.objects.filter(academic_year=from_year, is_active=True)
        .select_related("learner", "class_section")
    )
    if learner_ids is not None:
        source = source.filter(learner_id__in=learner_ids)

    promoted, skipped = [], []

    for enrolment in source:
        target_id = mapping.get(str(enrolment.class_section_id)) or mapping.get(
            enrolment.class_section_id
        )
        if not target_id:
            skipped.append(
                {"learner": enrolment.learner_id, "reason": "no_mapping"}
            )
            continue

        # BR-LRN-014
        if not enrolment.learner.is_active:
            skipped.append({"learner": enrolment.learner_id, "reason": "inactive"})
            continue

        # BR-LRN-015 — re-running a promotion must not duplicate.
        if Enrolment.objects.filter(
            learner=enrolment.learner, academic_year=to_year
        ).exists():
            skipped.append(
                {"learner": enrolment.learner_id, "reason": "already_enrolled"}
            )
            continue

        Enrolment.objects.create(
            learner=enrolment.learner,
            academic_year=to_year,
            class_section_id=target_id,
            roll_no=enrolment.roll_no,
            created_by=user,
            updated_by=user,
        )
        promoted.append(enrolment.learner_id)

    return {
        "promoted": len(promoted),
        "skipped": len(skipped),
        "promoted_learners": promoted,
        "skipped_details": skipped,
    }


def class_register(*, academic_year, class_section):
    """The learners in one class-section for a year, ordered for a register."""
    return (
        Enrolment.objects.filter(
            academic_year=academic_year, class_section=class_section, is_active=True
        )
        .select_related("learner")
        .order_by("roll_no", "learner__last_name", "learner__first_name")
    )
