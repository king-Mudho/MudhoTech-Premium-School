"""
Mark → result → report card → analytics.

Academics allocates the subject, Examinations holds the paper and the mark,
`marks_service` builds the card and Analytics draws the KPI. Four modules, one
number, and four chances for it to change on the way.

Legacy's version of this is why module 27 exists: thirteen "reports" across two
modules were the same `balanceshe.php` file, so a school asking for a learner's
performance got a balance sheet.
"""

from datetime import date
from decimal import Decimal

import pytest
from apps.analytics.services import kpi_service
from apps.examinations.models import Exam, ExamPaper, ExamResult
from apps.examinations.services import marks_service
from apps.examinations.services.marks_service import ExaminationError

pytestmark = pytest.mark.django_db


@pytest.fixture
def draft_exam(school):
    """Marked but not released. The state most of a term is spent in."""
    return Exam.objects.create(
        academic_year=school["year"], term=school["term"], name="Mid Term"
    )


@pytest.fixture
def exam(draft_exam):
    """Released to parents. `report_card` refuses anything else."""
    draft_exam.is_published = True
    draft_exam.save(update_fields=["is_published"])
    return draft_exam


@pytest.fixture
def paper(exam, school):
    return ExamPaper.objects.create(
        exam=exam,
        class_section=school["class_section"],
        subject=school["subject"],
        date_of_exam=date(2026, 3, 2),
        full_marks=Decimal("100"),
        pass_marks=Decimal("50"),
    )


def _kpi(dashboard, key):
    for kpi in dashboard["kpis"]:
        if kpi["key"] == key:
            return kpi
    raise AssertionError(f"no KPI named {key!r} in {[k['key'] for k in dashboard['kpis']]}")


def test_a_mark_entered_once_reads_the_same_everywhere(school, paper):
    """
    ★ The claim the whole reporting layer rests on.

    One mark, read back through the result row, the marks sheet and the report
    card. Legacy recomputed each of those in a different view file with its own
    SQL, which is how the same learner held two different averages on two
    different screens.
    """
    enrolment = school["enrolments"][0]
    marks_service.record_marks(
        paper=paper,
        entries=[{"enrolment": enrolment.pk, "marks_obtained": Decimal("72")}],
        user=school["admin"],
    )

    result = ExamResult.objects.get(paper=paper, enrolment=enrolment)
    assert result.marks_obtained == Decimal("72.00")
    assert result.was_present is True

    sheet = {row["enrolment"].pk: row["result"] for row in marks_service.marks_sheet(paper)}
    assert sheet[enrolment.pk].marks_obtained == Decimal("72.00")

    card = marks_service.report_card(enrolment=enrolment, exam=paper.exam)
    assert card["subjects"][0]["marks_obtained"] == Decimal("72.00")
    assert card["total_obtained"] == Decimal("72.00")
    assert card["overall_percentage"] == Decimal("72.00")


def test_an_absent_learner_is_not_a_zero(school, paper):
    """
    ★ BR-EXM-006, and the reason it is an integration concern rather than a
    module one.

    Legacy wrote 0 for an absent learner, so absence was indistinguishable from
    scoring nothing — and it pulled the average down on every screen that read
    it. The distinction only matters if it survives into the aggregate.
    """
    present, absent = school["enrolments"][0], school["enrolments"][1]
    marks_service.record_marks(
        paper=paper,
        entries=[
            {"enrolment": present.pk, "marks_obtained": Decimal("80")},
            {"enrolment": absent.pk, "marks_obtained": None, "was_present": False},
        ],
        user=school["admin"],
    )

    card = marks_service.report_card(enrolment=absent, exam=paper.exam)
    assert card["subjects_absent"] == 1
    assert card["subjects_sat"] == 0
    assert card["total_possible"] == Decimal("0.00"), (
        "an absent learner was scored out of the full mark, which reads as 0%"
    )

    dashboard = kpi_service.dashboard(school["admin"], year=school["year"])
    assert _kpi(dashboard, "average_score")["value"] == 80.0, (
        "the absent learner was counted as a zero and pulled the average down"
    )
    assert _kpi(dashboard, "results_recorded")["value"] == 1


def test_a_mark_above_the_paper_total_is_refused(school, paper):
    """
    BR-EXM-003. Legacy applied no upper bound at all, so 150/100 was accepted
    and every percentage derived from it was wrong — including the ones on the
    report card a parent reads.
    """
    with pytest.raises(ExaminationError):
        marks_service.record_marks(
            paper=paper,
            entries=[
                {"enrolment": school["enrolments"][0].pk, "marks_obtained": Decimal("150")}
            ],
            user=school["admin"],
        )
    assert ExamResult.objects.count() == 0


def test_marks_exist_before_they_are_released(school, draft_exam):
    """
    ★ Entering a mark and publishing it are two different acts.

    Legacy had no publish concept at all — a result was visible to whoever could
    reach the screen the moment a teacher typed it, including half-entered
    papers and marks still being checked. Here the marks land, and the report
    card refuses until somebody releases them.
    """
    paper = ExamPaper.objects.create(
        exam=draft_exam,
        class_section=school["class_section"],
        subject=school["subject"],
        full_marks=Decimal("100"),
        pass_marks=Decimal("50"),
    )
    marks_service.record_marks(
        paper=paper,
        entries=[{"enrolment": school["enrolments"][0].pk, "marks_obtained": Decimal("55")}],
        user=school["admin"],
    )
    assert ExamResult.objects.count() == 1

    with pytest.raises(ExaminationError):
        marks_service.report_card(
            enrolment=school["enrolments"][0], exam=draft_exam
        )

    draft_exam.is_published = True
    draft_exam.save(update_fields=["is_published"])
    card = marks_service.report_card(
        enrolment=school["enrolments"][0], exam=draft_exam
    )
    assert card["subjects"][0]["marks_obtained"] == Decimal("55.00")


def test_a_result_belongs_to_the_year_the_learner_sat_it_in(school, paper):
    """
    Results attach to the enrolment, not the learner — the same grain as
    attendance and homework.

    Legacy stored a bare `student_id`, so a mark followed a learner across years
    and a repeated form showed last year's results as this year's. The migration
    met 1,085 rows in exactly that shape.
    """
    enrolment = school["enrolments"][0]
    marks_service.record_marks(
        paper=paper,
        entries=[{"enrolment": enrolment.pk, "marks_obtained": Decimal("61")}],
        user=school["admin"],
    )

    result = ExamResult.objects.get()
    assert result.enrolment.academic_year_id == school["year"].pk
    assert result.paper.exam.academic_year_id == school["year"].pk


def test_the_report_card_over_the_api_reads_what_the_teacher_typed(
    school, paper, admin_client
):
    """Across HTTP, because that is where a parent's report actually comes from."""
    marks_service.record_marks(
        paper=paper,
        entries=[{"enrolment": school["enrolments"][0].pk, "marks_obtained": Decimal("64")}],
        user=school["admin"],
    )

    response = admin_client.get(
        "/api/v1/examinations/report-card/",
        {"enrolment": school["enrolments"][0].pk, "exam": paper.exam_id},
    )
    assert response.status_code == 200, response.data

    body = response.json()
    assert body["subjects"], f"the report card carries no subjects: {body}"
    assert body["subjects"][0]["marks_obtained"] == "64.00"
    # Money is a string over the wire; marks are too, for the same reason —
    # a float would not survive the round trip intact.
    assert body["overall_percentage"] == "64.00"


def test_analytics_reads_the_examinations_module_rather_than_its_own_copy(
    school, paper
):
    """
    ★ The defect module 27 was built to answer.

    Legacy's BI layer re-implemented every figure in its own view file, and
    thirteen of its "reports" were literally the balance sheet. A KPI that
    disagrees with the module it summarises is worse than no KPI.
    """
    marks_service.record_marks(
        paper=paper,
        entries=[
            {"enrolment": school["enrolments"][0].pk, "marks_obtained": Decimal("70")},
            {"enrolment": school["enrolments"][1].pk, "marks_obtained": Decimal("50")},
        ],
        user=school["admin"],
    )

    cards = [
        marks_service.report_card(enrolment=enrolment, exam=paper.exam)
        for enrolment in school["enrolments"][:2]
    ]
    from_module = sum(card["overall_percentage"] for card in cards) / 2

    dashboard = kpi_service.dashboard(school["admin"], year=school["year"])
    from_analytics = Decimal(str(_kpi(dashboard, "average_score")["value"]))

    assert from_module == Decimal("60.00")
    assert from_analytics == from_module, (
        f"analytics says {from_analytics}, the report cards say {from_module} — "
        f"the two are computing the number separately"
    )


def test_a_kpi_a_user_may_not_see_is_withheld_rather_than_zeroed(school, teacher):
    """
    ★ The dashboard is one endpoint reading eight modules, so it is the single
    largest permission surface in the system.

    A KPI the caller may not see must be **absent**, not shown as zero — a zero
    is a claim about the data, and "the school has no debtors" is a different
    statement from "you may not see the debtors".
    """
    dashboard = kpi_service.dashboard(teacher, year=school["year"])
    keys = {kpi["key"] for kpi in dashboard["kpis"]}

    assert "results_recorded" in keys, "a teacher should see examination KPIs"
    assert not {"fees_billed", "fees_collected", "fees_outstanding"} & keys, (
        f"a teacher was shown billing KPIs: {keys}"
    )
