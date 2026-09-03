"""
Migrating a whole small school, end to end.

Each test names the legacy behaviour it is holding the line against, because
that is the only thing that makes a migration test meaningful — "it created a
learner" proves nothing; "it refused to attach money to a learner who does not
exist" is the point.
"""

from decimal import Decimal

import pytest

from apps.accounts.models import Role, User
from apps.billing.models import Invoice, InvoiceLine, Payment, PaymentAllocation
from apps.examinations.models import Exam, ExamPaper, ExamResult
from apps.learners.models import Enrolment, Guardian, Learner, LearnerGuardian
from apps.legacy.models import MigratedRecord, MigrationIssue, RunState, Severity
from apps.legacy.runner import migrate
from apps.legacy.sources import DictSource
from apps.schoolsettings.models import AcademicYear
from apps.staff.models import StaffProfile

from .conftest import LEGACY

pytestmark = pytest.mark.django_db


def run(source, **kwargs):
    kwargs.setdefault("dry_run", False)
    return migrate(source, **kwargs)


def codes(run_result):
    return set(run_result.issue_codes)


# --------------------------------------------------------------- the happy path


def test_a_whole_school_migrates(legacy):
    result = run(legacy)

    assert result.run.state == RunState.COMPLETED
    assert Learner.objects.count() == 1
    assert Enrolment.objects.count() == 1
    assert StaffProfile.objects.count() == 1
    assert Invoice.objects.count() == 1
    assert Payment.objects.count() == 1
    assert ExamResult.objects.count() == 1


def test_every_migrated_row_carries_its_provenance(legacy):
    """
    Six months after cutover, "where did this learner come from?" is the only
    question that matters and it cannot be answered from the learner row.
    """
    run(legacy)

    learner = Learner.objects.get()
    record = MigratedRecord.objects.get(
        target_model="learners.Learner", target_pk=str(learner.pk)
    )
    assert record.legacy_table == "students"
    assert record.legacy_pk == "1"


def test_the_run_records_the_sources_fingerprint(legacy):
    result = run(legacy)
    assert result.run.source_fingerprint == legacy.fingerprint
    assert result.run.source_label == "test-school.sql"


# ------------------------------------------------------------------- dry runs


def test_a_dry_run_writes_nothing(legacy):
    result = migrate(legacy, dry_run=True)

    assert Learner.objects.count() == 0
    assert Payment.objects.count() == 0
    # ...but it still reports what it would have done.
    assert result.outcomes.get("created", 0) > 0


def test_a_dry_run_still_counts_its_blockers(legacy_factory):
    """
    The counts are the entire point of a dry run. Reading them back from the
    table would report zero on exactly the run whose blockers matter most,
    because the table is rolled back with everything else.
    """
    source = legacy_factory(
        student_fees_deposite=[
            {**LEGACY["student_fees_deposite"][0], "student_fees_master_id": 9999}
        ]
    )
    result = migrate(source, dry_run=True)
    assert result.blockers > 0


# ------------------------------------------------------------- idempotency


def test_running_twice_does_not_duplicate_anything(legacy):
    """
    A migration is re-run after a failure. Duplicating payments on the second
    attempt is the failure mode that costs a school real money.
    """
    run(legacy)
    first = (Learner.objects.count(), Payment.objects.count(), Invoice.objects.count())

    run(legacy)
    assert (
        Learner.objects.count(),
        Payment.objects.count(),
        Invoice.objects.count(),
    ) == first


def test_a_later_run_resolves_ids_from_the_earlier_one(legacy):
    """
    `--only billing` after `--only people` has to find the learners, or it
    silently skips every invoice and reports success.
    """
    run(legacy, only=["people"])
    assert Invoice.objects.count() == 0

    run(legacy, only=["billing"])
    assert Invoice.objects.count() == 1
    assert Invoice.objects.get().enrolment.learner.admission_no == "ADM001"


def test_one_sources_ids_are_never_used_for_another(legacy, legacy_factory):
    """
    Two schools' dumps both have a `students#1`. Mixing their id maps would
    attach one school's fees to the other school's children.
    """
    run(legacy)

    other = legacy_factory(
        students=[{**LEGACY["students"][0], "admission_no": "OTHER1"}]
    )
    assert other.fingerprint != legacy.fingerprint
    run(other)

    # Both schools' learner #1 exist side by side, neither overwritten.
    assert set(Learner.objects.values_list("admission_no", flat=True)) == {
        "ADM001",
        "OTHER1",
    }


# ------------------------------------------------------- credentials refused


def test_no_legacy_password_is_ever_carried_across(legacy):
    """
    `users.password varchar(50)` is plain text — 1,613 of them in one backup in
    this repository. Migrating them moves a breach rather than ending one.
    """
    run(legacy)

    user = StaffProfile.objects.get().user
    assert not user.has_usable_password()
    assert user.check_password("letmein") is False
    assert user.is_active is False
    assert user.must_change_password is True


def test_the_discarded_passwords_are_reported(legacy):
    result = run(legacy)
    assert "plaintext_passwords_discarded" in codes(result)


def test_no_legacy_permission_is_granted(legacy_factory):
    """
    The legacy catalogue borrows Academics' `class` code across 47 controllers
    and omits modules 21 and 22 entirely. Copying it imports its gaps, so a
    migrated role arrives with its name and nothing else.
    """
    source = legacy_factory(
        roles=[{"id": 2, "name": "Fees Clerk", "slug": "fees-clerk",
                "is_active": 1, "is_system": 0, "is_superadmin": 0}]
    )
    result = run(source)

    role = Role.objects.get(code="fees-clerk")
    assert StaffProfile.objects.get().user.roles.filter(pk=role.pk).exists()
    assert not role.permissions.exists()
    assert "permissions_not_migrated" in codes(result)


def test_matching_a_seeded_role_grants_its_permissions_and_says_so(legacy):
    """
    A legacy role whose slug matches one the new system already seeds is the
    right thing to reuse — but reusing it hands the new system's permissions to
    whoever held the legacy role, and that cannot happen quietly.
    """
    seeded = Role.objects.get(code="teacher")
    assert seeded.permissions.exists()  # the seeded catalogue, not the migration

    result = run(legacy)

    assert StaffProfile.objects.get().user.roles.filter(pk=seeded.pk).exists()
    assert "role_matched_existing" in codes(result)


# ------------------------------------------------ money: nothing is invented


def test_the_charge_comes_from_the_price_list_when_the_column_is_empty(legacy):
    """
    ★ `student_fees_master.amount` is `0.00` on all 95 live rows. The column
    that should hold what a learner was charged was never written — legacy
    re-derived it from the price list on every screen, which is why no two of
    its reports agreed.
    """
    result = run(legacy)

    invoice = Invoice.objects.get()
    assert invoice.total == Decimal("425.0000")  # 50 levy + 375 tuition
    assert "charge_taken_from_price_list" in codes(result)


def test_the_invoice_gets_a_line_per_fee_type(legacy):
    """Legacy has no invoice lines at all, so "what is the $50 for?" was unanswerable."""
    run(legacy)

    lines = InvoiceLine.objects.order_by("amount")
    assert [(line.fee_type.name, line.amount) for line in lines] == [
        ("Levy", Decimal("50.0000")),
        ("Tuition", Decimal("375.0000")),
    ]


def test_a_stored_charge_wins_over_the_price_list_and_the_clash_is_recorded(
    legacy_factory,
):
    source = legacy_factory(
        student_fees_master=[
            {**LEGACY["student_fees_master"][0], "amount": "500.00"}
        ]
    )
    result = run(source)

    assert Invoice.objects.get().total == Decimal("500.0000")
    assert "charge_disagrees_with_price_list" in codes(result)


def test_a_payment_becomes_a_row_and_an_allocation(legacy):
    """
    BR-BIL-004. Legacy read `amount_detail['amount']` at the top level, where
    nothing lives, so every learner appeared to owe the full fee no matter what
    they had paid.
    """
    run(legacy)

    payment = Payment.objects.get()
    assert payment.amount == Decimal("80.0000")
    assert payment.method == "mobile_money"  # "ECOCASH USD"
    assert PaymentAllocation.objects.get().amount == Decimal("80.0000")

    invoice = Invoice.objects.get()
    assert invoice.amount_paid == Decimal("80.0000")
    assert invoice.balance == Decimal("345.0000")
    assert invoice.status == "part_paid"


def test_one_legacy_row_holding_several_payments_becomes_several(legacy_factory):
    """
    `amount_detail` is keyed by an arbitrary index and holds one entry per
    payment — which is why the baseline's "127 deposits" is a row count.
    """
    source = legacy_factory(
        student_fees_deposite=[
            {
                **LEGACY["student_fees_deposite"][0],
                "amount_detail": (
                    '{"1":{"amount":"80","date":"2025-02-17","payment_mode":"cash"},'
                    '"2":{"amount":"100","date":"2025-03-01","payment_mode":"cash"}}'
                ),
            }
        ]
    )
    result = run(source)

    assert Payment.objects.count() == 2
    assert sorted(Payment.objects.values_list("amount", flat=True)) == [
        Decimal("80.0000"),
        Decimal("100.0000"),
    ]
    # Both cannot keep the row's single receipt number.
    assert set(Payment.objects.values_list("number", flat=True)) == {
        "REC0001-1",
        "REC0001-2",
    }
    assert "receipt_split" in codes(result)


def test_money_that_cannot_be_attributed_is_refused_not_guessed(legacy_factory):
    """
    ★ 21 live deposit rows — $3,735, one dollar in six of everything the school
    has taken — point at a `student_fees_master` that was deleted. Legacy
    deletes an invoice and leaves its payments behind.

    Attaching that money to a plausible learner would be inventing financial
    history. It is refused and listed.
    """
    source = legacy_factory(
        student_fees_deposite=[
            {**LEGACY["student_fees_deposite"][0], "student_fees_master_id": 9999}
        ]
    )
    result = run(source)

    assert Payment.objects.count() == 0
    assert "dangling_reference" in codes(result)
    assert result.blockers >= 1


def test_a_zero_or_negative_receipt_is_not_a_payment(legacy_factory):
    source = legacy_factory(
        student_fees_deposite=[
            {
                **LEGACY["student_fees_deposite"][0],
                "amount_detail": '{"1":{"amount":"0","date":"2025-02-17"}}',
            }
        ]
    )
    result = run(source)

    assert Payment.objects.count() == 0
    assert "non_positive_payment" in codes(result)


def test_a_colliding_receipt_number_is_suffixed_and_reported(legacy_factory):
    """
    BR-BIL-002. Legacy built receipt numbers as `"REC" + COUNT(*) + 1` — a
    COUNT, not a MAX — so deleting any deposit made the next receipt reuse a
    number that was already issued.
    """
    deposit = LEGACY["student_fees_deposite"][0]
    source = legacy_factory(
        student_fees_deposite=[
            deposit,
            {**deposit, "id": 2, "receipt": "REC0001"},
        ]
    )
    result = run(source)

    numbers = set(Payment.objects.values_list("number", flat=True))
    assert numbers == {"REC0001", "REC0001.2"}
    assert "duplicate_receipt_number" in codes(result)


def test_no_journal_entry_is_invented(legacy):
    """
    The live database has 50 configured accounts, 127 deposits and `journal` = 0.
    There is no accounting history to reproduce, and manufacturing one would
    make the new ledger disagree with every statement already issued.
    """
    from apps.finance.models import JournalEntry

    run(legacy)
    assert Payment.objects.count() == 1
    assert JournalEntry.objects.count() == 0


# --------------------------------------------------------------- examinations


def test_an_exam_with_no_session_recovers_its_year_from_its_schedules(legacy):
    """
    ★ `exams.sesion_id` is `0` on every exam in the live database. Reading it
    literally drops both exams, all 116 schedules and all 1,085 results — the
    largest body of real data in the system.
    """
    result = run(legacy)

    exam = Exam.objects.get()
    assert exam.academic_year.name == "2025"
    assert ExamPaper.objects.count() == 1
    assert ExamResult.objects.count() == 1
    assert "exam_session_recovered" in codes(result)


def test_a_deleted_exam_is_reconstructed_rather_than_losing_its_marks(
    legacy_factory,
):
    """
    5 of 116 live schedules point at exams 1 and 2, which no longer exist.
    Marks cannot be re-entered from anywhere, so a labelled placeholder beats
    discarding them.
    """
    source = legacy_factory(exams=[])
    result = run(source)

    exam = Exam.objects.get()
    assert exam.name == "Deleted exam 3 (recovered)"
    assert ExamResult.objects.count() == 1
    assert "exam_reconstructed" in codes(result)


def test_an_absent_learner_gets_no_mark(legacy_factory):
    """
    BR-EXM-006. Legacy wrote 0 for an absent learner, indistinguishable from
    sitting the paper and scoring nothing — and it dragged every average down.
    """
    source = legacy_factory(
        exam_results=[
            {**LEGACY["exam_results"][0], "attendence": "0", "get_marks": "0.00"}
        ]
    )
    run(source)

    result_row = ExamResult.objects.get()
    assert result_row.was_present is False
    assert result_row.marks_obtained is None


def test_a_mark_above_the_paper_total_is_refused(legacy_factory):
    """
    BR-EXM-003. Legacy applied no upper bound, so 150/100 was accepted and every
    percentage derived from it was wrong. Migrating it silently would carry the
    corruption into a system that reports on it.
    """
    source = legacy_factory(
        exam_results=[{**LEGACY["exam_results"][0], "get_marks": "150.00"}]
    )
    result = run(source)

    assert ExamResult.objects.count() == 0
    assert "marks_above_full" in codes(result)


def test_a_pass_mark_above_the_full_mark_is_clamped(legacy_factory):
    """BR-EXM-004 is a CHECK constraint here, so the row cannot land as recorded."""
    source = legacy_factory(
        exam_schedules=[
            {**LEGACY["exam_schedules"][0], "passing_marks": 150, "full_marks": 100}
        ]
    )
    result = run(source)

    paper = ExamPaper.objects.get()
    assert paper.pass_marks == paper.full_marks == Decimal("100.00")
    assert "pass_mark_above_total" in codes(result)


def test_two_marks_for_one_learner_and_paper_are_collapsed(legacy_factory):
    """
    BR-EXM-002. Legacy has no unique constraint, so a re-entered mark became a
    second row and every total counted both.
    """
    source = legacy_factory(
        exam_results=[
            LEGACY["exam_results"][0],
            {**LEGACY["exam_results"][0], "id": 2, "get_marks": "81.00"},
        ]
    )
    result = run(source)

    assert ExamResult.objects.count() == 1
    assert ExamResult.objects.get().marks_obtained == Decimal("81.00")
    assert "duplicate_result_conflicting" in codes(result)


# ------------------------------------------------------------------- people


def test_one_parent_in_two_slots_becomes_one_guardian(legacy):
    """
    Legacy keeps father, mother and guardian as thirty columns on the learner
    row, and the same person is routinely typed into two of them.
    """
    result = run(legacy)

    assert Guardian.objects.count() == 1
    assert LearnerGuardian.objects.count() == 1
    assert LearnerGuardian.objects.get().is_primary is True
    assert "guardian_in_two_slots" in codes(result)


def test_a_learner_without_an_admission_number_is_refused(legacy_factory):
    """
    The admission number is the learner's identity across fees, results and
    receipts. Inventing one lets the same child be migrated twice on a re-run.
    """
    source = legacy_factory(
        students=[{**LEGACY["students"][0], "admission_no": ""}]
    )
    result = run(source)

    assert Learner.objects.count() == 0
    assert "missing_admission_no" in codes(result)


def test_a_placeholder_email_is_dropped_not_stored(legacy):
    """Legacy wrote "NA" into `varchar(100)` email columns with no validation."""
    run(legacy)
    assert Learner.objects.get().email == ""


def test_divorced_maps_to_separated_rather_than_being_lost(legacy):
    run(legacy)
    assert StaffProfile.objects.get().marital_status == "separated"


# ------------------------------------------------------------------ the year


def test_the_current_year_is_not_the_newest_seeded_one(legacy):
    """
    `sessions.is_active` is `'no'` on every row including the year being taught,
    and the vendor seeds sessions to 2029-30. "Newest" would make an empty
    future year current and hide every learner in the system.
    """
    result = run(legacy)

    assert AcademicYear.objects.get(is_current=True).name == "2025"
    assert "current_year_chosen" in codes(result)


def test_the_year_falls_back_to_enrolments_when_settings_are_silent(
    legacy_factory,
):
    source = legacy_factory(sch_settings=[{"id": 1, "name": "X", "session_id": 0}])
    run(source)
    assert AcademicYear.objects.get(is_current=True).name == "2025"


# ------------------------------------------------------- dangling references


def test_an_enrolment_for_a_missing_learner_is_refused(legacy_factory):
    """
    268 of 274 `student_session` rows in one dump are orphans — enrolments for
    students that were deleted. Legacy has no foreign keys in 177 tables.
    """
    source = legacy_factory(
        student_session=[{**LEGACY["student_session"][0], "student_id": 9999}]
    )
    result = run(source)

    assert Enrolment.objects.count() == 0
    assert "dangling_reference" in codes(result)


def test_an_allocation_whose_teacher_is_gone_does_not_cost_the_marks(
    legacy_factory,
):
    """
    `SubjectAllocation.teacher` is NOT NULL, so an allocation with nobody in it
    cannot exist — but a paper needs only a class and a subject, and refusing
    one over a missing teacher would discard every mark on it.
    """
    source = legacy_factory(staff=[])
    result = run(source)

    assert StaffProfile.objects.count() == 0
    assert "allocation_without_teacher" in codes(result)
    # The marks survive regardless.
    assert ExamResult.objects.count() == 1


# ------------------------------------------------------------ the issue log


def test_issues_are_written_with_enough_detail_to_act_on(legacy_factory):
    source = legacy_factory(
        student_fees_deposite=[
            {**LEGACY["student_fees_deposite"][0], "student_fees_master_id": 9999}
        ]
    )
    run(source)

    issue = MigrationIssue.objects.filter(
        legacy_table="student_fees_deposite", severity=Severity.BLOCKER
    ).first()
    assert issue is not None
    assert issue.legacy_pk == "1"
    assert "9999" in issue.detail


def test_a_missing_table_is_a_notice_not_a_crash():
    """A source from a different vendor version simply lacks tables."""
    source = DictSource({"sessions": [{"id": 1, "session": "2025"}]})
    result = run(source)

    assert result.run.state == RunState.COMPLETED
    assert "table_absent" in codes(result)


def test_a_teacher_reference_is_the_user_not_the_employment_record(legacy):
    """
    `SubjectAllocation.teacher` and `ClassTeacher.teacher` are foreign keys to
    **accounts.User** — the person who signs in — not to `StaffProfile`.

    Resolving the wrong one passes whenever the two tables' ids happen to line
    up, which they do in an empty database. This test makes them diverge first,
    which is what the real database looks like and what caught the bug.
    """
    from apps.academics.models import SubjectAllocation

    # Push the User sequence past the StaffProfile sequence.
    for n in range(3):
        User.objects.create_user(username=f"filler{n}", password=None)

    run(legacy)

    profile = StaffProfile.objects.get()
    allocation = SubjectAllocation.objects.get()
    assert profile.pk != profile.user_id, "the ids must diverge for this to prove anything"
    assert allocation.teacher_id == profile.user_id
