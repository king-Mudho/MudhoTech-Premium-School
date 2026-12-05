"""
Enrolment and promotion.

BR-LRN-006  Enrolment places a learner in a class-section for one academic year.
BR-LRN-011  A learner is enrolled at most once per academic year.
BR-LRN-013  Promotion creates NEXT year's enrolment; it never edits the current one.
BR-LRN-014  Only active learners are promoted.
BR-LRN-015  Promotion is idempotent — re-running skips learners already enrolled.
BR-LRN-016  Promotion checks every target class first, and a roll number already
            taken in the target class is cleared rather than failing the run.
BR-LRN-017  A transfer refuses a roll number already taken in the new class.
"""

from django.db import transaction

from apps.academics.models import ClassSection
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
    enrolment = Enrolment.objects.select_for_update().get(pk=enrolment.pk)
    new_roll = enrolment.roll_no if roll_no is None else roll_no
    # BR-LRN-017. Checked here so the clerk gets a message, not a server error;
    # the database constraint remains the backstop.
    if new_roll and Enrolment.objects.filter(
        academic_year_id=enrolment.academic_year_id,
        class_section=class_section,
        roll_no=new_roll,
    ).exclude(pk=enrolment.pk).exists():
        raise EnrolmentError(
            "roll_no_taken",
            f"Roll number {new_roll} is already used in {class_section} this year. "
            "Choose another roll number or leave it blank.",
        )
    enrolment.class_section = class_section
    enrolment.roll_no = new_roll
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

    source = list(source)

    def target_for(enrolment):
        return mapping.get(str(enrolment.class_section_id)) or mapping.get(
            enrolment.class_section_id
        )

    # BR-LRN-016. Check every target a learner would go into before inserting
    # anything: an unknown id used to surface as a foreign-key error at commit,
    # a server error. Mapping entries for classes with nobody in them are
    # ignored, as before.
    target_ids = set()
    for enrolment in source:
        value = target_for(enrolment)
        if not value:
            continue
        try:
            target_ids.add(int(value))
        except (TypeError, ValueError):
            raise EnrolmentError("unknown_class_section", f"{value!r} is not a class.")
    known = set(ClassSection.objects.filter(pk__in=target_ids).values_list("pk", flat=True))
    missing = sorted(target_ids - known)
    if missing:
        raise EnrolmentError(
            "unknown_class_section",
            f"No class with id {', '.join(map(str, missing))}. Nothing was promoted.",
        )

    # Roll numbers already used in each target class next year, kept up to date
    # as this run inserts, so two classes merging into one cannot collide.
    taken = {}
    for cs_id, roll in Enrolment.objects.filter(
        academic_year=to_year, class_section_id__in=target_ids
    ).exclude(roll_no="").values_list("class_section_id", "roll_no"):
        taken.setdefault(cs_id, set()).add(roll)

    promoted, skipped, cleared = [], [], []

    for enrolment in source:
        target_id = target_for(enrolment)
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

        target_id = int(target_id)
        roll_no = enrolment.roll_no
        if roll_no and roll_no in taken.setdefault(target_id, set()):
            cleared.append({"learner": enrolment.learner_id, "roll_no": roll_no})
            roll_no = ""
        elif roll_no:
            taken[target_id].add(roll_no)

        Enrolment.objects.create(
            learner=enrolment.learner,
            academic_year=to_year,
            class_section_id=target_id,
            roll_no=roll_no,
            created_by=user,
            updated_by=user,
        )
        promoted.append(enrolment.learner_id)

    return {
        "promoted": len(promoted),
        "skipped": len(skipped),
        "promoted_learners": promoted,
        "skipped_details": skipped,
        # Learners placed without their old roll number because it was taken.
        "roll_numbers_cleared": cleared,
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
