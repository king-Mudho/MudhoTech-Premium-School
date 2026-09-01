"""
KPIs, trends and the attendance/performance analysis.

★ Legacy's BI suite had 41 methods and 2 permission checks, both of them a
copy-pasted pair belonging to another report. Nine of its views were the balance
sheet copy-pasted, and three of them fatal-error on submission.
"""

from datetime import date
from decimal import Decimal

import pytest

from apps.analytics.services import insight_service, kpi_service, trend_service
from apps.analytics.services.insight_service import InsightError
from apps.analytics.services.kpi_service import KpiError
from apps.analytics.services.trend_service import TrendError

pytestmark = pytest.mark.django_db

FROM = date(2026, 1, 1)
TO = date(2026, 12, 31)


def _kpis(user, **kwargs):
    result = kpi_service.dashboard(user, date_from=FROM, date_to=TO, **kwargs)
    return {kpi["key"]: kpi for kpi in result["kpis"]}


# ------------------------------------------------------------------ ★ KPIs


def test_the_dashboard_counts_enrolment(admin_user, year, make_learner):
    make_learner()
    make_learner()

    assert _kpis(admin_user)["enrolled"]["value"] == 2


def test_the_dashboard_computes_an_attendance_rate(
    admin_user, year, make_learner, mark_attendance
):
    mark_attendance(make_learner(), present=8, absent=2)

    kpi = _kpis(admin_user)["attendance_rate"]

    assert kpi["value"] == 80.0
    assert kpi["unavailable"] == ""


def test_an_attendance_rate_with_no_registers_is_none_not_zero(
    admin_user, year, make_learner
):
    """
    ★ BR-BI-003. A school that has not taken a register did not have 0%
    attendance.
    """
    make_learner()

    kpi = _kpis(admin_user)["attendance_rate"]

    assert kpi["value"] is None
    assert "No attendance recorded" in kpi["unavailable"]


def test_a_collection_rate_with_nothing_invoiced_is_none(admin_user, year):
    kpi = _kpis(admin_user)["collection_rate"]

    assert kpi["value"] is None
    assert "Nothing was invoiced" in kpi["unavailable"]


def test_an_average_score_with_no_marks_is_none(admin_user, year, make_learner):
    make_learner()

    kpi = _kpis(admin_user)["average_score"]

    assert kpi["value"] is None
    assert "No marks recorded" in kpi["unavailable"]


def test_the_average_score_is_a_percentage_of_full_marks(
    admin_user, year, make_learner, record_mark
):
    """Not a raw mark — `full_marks` is a real column that can differ from 100."""
    record_mark(make_learner(), 80)
    record_mark(make_learner(), 40)

    assert _kpis(admin_user)["average_score"]["value"] == 60.0


def test_every_kpi_names_its_module(admin_user, year, make_learner):
    """★ BR-BI-001. A KPI declares where it came from."""
    make_learner()

    for kpi in kpi_service.dashboard(
        admin_user, date_from=FROM, date_to=TO
    )["kpis"]:
        assert kpi["module"], kpi["key"]
        assert kpi["note"], kpi["key"]


def test_a_kpi_you_may_not_see_is_omitted(bi_only_user, year, make_learner):
    """
    ★ BR-BI-002. Holding `reporting.bi` is not holding the fee ledger.

    Legacy's BI dashboard checked nothing, so anybody reaching the admin area
    saw collections, outstanding fees and exam results.
    """
    make_learner()

    keys = set(_kpis(bi_only_user))

    assert keys == set(), "a BI grant alone reveals no figure from any module"


def test_an_administrator_sees_the_financial_kpis(admin_user, year, make_learner):
    make_learner()

    keys = set(_kpis(admin_user))

    assert {"invoiced", "collected", "outstanding"} <= keys


def test_a_backwards_range_is_refused(admin_user, year):
    with pytest.raises(KpiError) as exc:
        kpi_service.dashboard(admin_user, date_from=TO, date_to=FROM)
    assert exc.value.code == "range_backwards"


def test_no_current_year_is_refused(admin_user, db, seeded):
    with pytest.raises(KpiError) as exc:
        kpi_service.dashboard(admin_user, date_from=FROM, date_to=TO)
    assert exc.value.code == "no_current_year"


# ----------------------------------------------------------------- ★ trends


def test_a_trend_covers_every_month_including_empty_ones(admin_user, year):
    """
    ★ BR-BI-004. A series that omits its empty months draws a chart that lies
    about time.
    """
    result = trend_service.trend(
        admin_user, series="collections",
        date_from=date(2026, 1, 1), date_to=date(2026, 6, 30),
    )

    assert result["months"] == 6
    assert [point["month"] for point in result["points"]] == [
        "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06",
    ]


def test_a_trend_spanning_a_year_boundary(admin_user, year):
    result = trend_service.trend(
        admin_user, series="collections",
        date_from=date(2025, 11, 1), date_to=date(2026, 2, 28),
    )

    assert [point["month"] for point in result["points"]] == [
        "2025-11", "2025-12", "2026-01", "2026-02",
    ]


def test_an_attendance_trend_reports_the_rate_per_month(
    admin_user, year, make_learner, mark_attendance
):
    mark_attendance(make_learner(), present=8, absent=2, start=date(2026, 3, 2))

    result = trend_service.trend(
        admin_user, series="attendance",
        date_from=date(2026, 3, 1), date_to=date(2026, 4, 30),
    )

    march = next(p for p in result["points"] if p["month"] == "2026-03")
    april = next(p for p in result["points"] if p["month"] == "2026-04")

    assert march["attendance_rate"] == 80.0
    # ★ BR-BI-005. April had no registers, so its rate is None, not 0.
    assert april["attendance_rate"] is None
    assert april["days_counted"] == 0


def test_an_unknown_series_is_refused(admin_user, year):
    with pytest.raises(TrendError) as exc:
        trend_service.trend(
            admin_user, series="vibes", date_from=FROM, date_to=TO
        )
    assert exc.value.code == "unknown_series"


def test_a_backwards_trend_range_is_refused(admin_user, year):
    with pytest.raises(TrendError) as exc:
        trend_service.trend(
            admin_user, series="collections", date_from=TO, date_to=FROM
        )
    assert exc.value.code == "range_backwards"


def test_a_range_beyond_five_years_is_refused(admin_user, year):
    with pytest.raises(TrendError) as exc:
        trend_service.trend(
            admin_user, series="collections",
            date_from=date(2000, 1, 1), date_to=date(2026, 12, 31),
        )
    assert exc.value.code == "range_too_long"


def test_a_series_you_may_not_see_is_refused(bi_only_user, year):
    """★ The BI grant does not carry the billing grant."""
    assert trend_service.available_to(bi_only_user) == []

    with pytest.raises(TrendError) as exc:
        trend_service.trend(
            bi_only_user, series="collections", date_from=FROM, date_to=TO
        )
    assert exc.value.code == "not_permitted"


def test_a_teacher_may_see_the_attendance_series(teacher_user, year):
    """A teacher holds `attendance.report`, so that series is theirs."""
    available = trend_service.available_to(teacher_user)

    assert "attendance" in available
    assert "collections" not in available


# ------------------------------------------------ ★ attendance vs performance


def _cohort(make_learner, mark_attendance, record_mark, n, *, correlated=True):
    """`n` learners; when correlated, attendance and score rise together."""
    for i in range(n):
        enrolment = make_learner()
        present = 5 + i
        mark_attendance(enrolment, present=present, absent=max(0, 15 - present))
        record_mark(enrolment, (30 + i * 4) if correlated else 50)


def test_a_small_sample_is_not_reported(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    """
    ★ BR-BI-006 — the rule this report exists to hold.

    A coefficient over four learners is noise with a decimal point. Legacy's
    `attendancevspass` would have drawn it as confidently as one over four
    hundred.
    """
    _cohort(make_learner, mark_attendance, record_mark, 4)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 4
    assert result["reportable"] is False
    assert result["coefficient"] is None
    assert "at least 10" in result["interpretation"].lower()


def test_a_sufficient_sample_is_reported(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    _cohort(make_learner, mark_attendance, record_mark, 12)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 12
    assert result["reportable"] is True
    assert result["coefficient"] > 0.9, "attendance and score rise together here"
    assert "attend more tend to score higher" in result["interpretation"]


def test_the_interpretation_never_claims_causation(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    """★ The wording is deliberate: this describes, it does not explain."""
    _cohort(make_learner, mark_attendance, record_mark, 12)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert "not what caused it" in result["interpretation"]
    for word in ("because", "causes", "leads to"):
        assert word not in result["interpretation"].lower()


def test_no_spread_means_no_coefficient(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    """
    Every learner scoring the same leaves nothing for attendance to vary with.
    The arithmetic says so by dividing by zero; the service reports it.
    """
    for i in range(12):
        enrolment = make_learner()
        mark_attendance(enrolment, present=5 + i, absent=max(0, 15 - (5 + i)))
        record_mark(enrolment, 50)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 12
    assert result["coefficient"] is None
    assert result["reportable"] is False


def test_a_learner_with_no_attendance_is_excluded_not_zeroed(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    """
    ★ BR-BI-007. Counting an unrecorded learner as 0% attendance would drag the
    line down and invent a relationship.
    """
    counted = make_learner()
    mark_attendance(counted, present=10)
    record_mark(counted, 70)

    ignored = make_learner()
    record_mark(ignored, 70)          # marks, but no attendance

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 1
    assert result["rows"][0]["admission_no"] == counted.learner.admission_no


def test_a_learner_with_no_marks_is_excluded(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    with_marks = make_learner()
    mark_attendance(with_marks, present=10)
    record_mark(with_marks, 70)

    without = make_learner()
    mark_attendance(without, present=10)      # attendance, but no marks

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 1


def test_the_rows_carry_both_measures(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    enrolment = make_learner()
    mark_attendance(enrolment, present=8, absent=2)
    record_mark(enrolment, 65)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )
    row = result["rows"][0]

    assert row["attendance_rate"] == 80.0
    assert row["average_score"] == 65.0
    assert row["results_counted"] == 1
    assert row["days_counted"] == 10


def test_the_analysis_can_be_narrowed_to_one_class(
    admin_user, year, grade4, grade5, make_learner, mark_attendance, record_mark
):
    here = make_learner(class_section=grade4)
    mark_attendance(here, present=10)
    record_mark(here, 70)

    elsewhere = make_learner(class_section=grade5)
    mark_attendance(elsewhere, present=10)
    record_mark(elsewhere, 70)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO, class_section=grade4
    )

    assert result["sample"] == 1
    assert result["class_section"] == str(grade4)


def test_an_empty_cohort_reports_nothing_rather_than_failing(admin_user, year):
    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 0
    assert result["reportable"] is False
    assert result["mean_attendance"] is None


def test_a_backwards_range_is_refused_by_the_analysis(admin_user, year):
    with pytest.raises(InsightError) as exc:
        insight_service.attendance_vs_performance(
            year=year, date_from=TO, date_to=FROM
        )
    assert exc.value.code == "range_backwards"


def test_describe_is_honest_about_weak_relationships():
    assert "Very weak or no relationship" in insight_service.describe(0.1)
    assert "No relationship can be measured" in insight_service.describe(None)
    assert "strong" in insight_service.describe(0.85)
    assert "lower" in insight_service.describe(-0.85)
