"""
Functional parity — BI Reports.

Three defects define this module, and the first two are the module-26 pattern at
a larger scale.

★ **Nine BI report views are `balanceshe.php` copy-pasted.** `ipo/academic`,
`ipo/attendance`, `ipo/behavioral`, `ipo/feesoutstanding`, `ipo/gross`,
`ipo/outstanding`, `ipo/profitability`, `ipo/stockcons` and
`financial/invoiced_received` are each **1,058 lines** — the balance sheet's
length — and `diff` against it yields **four lines**, which is **two changed
lines**: a box title and a form action. "Profitability Analysis", "Academic
Performance", "Behavioural" and "Stock Consumption" all render a balance sheet.
Together with module 26's four fixed-asset reports, **thirteen "reports" in this
system are the same file**.

★ **Three BI reports cannot run at all.** `financial()`, `outstanding_uniform()`
and `fees_uniform()` each call `$this->calculate_net_profit(...)`, which exists
**only** as a `private` method on the unrelated `Balancesheet` controller.
`Bireports` cannot reach it — the call is a fatal
"Call to undefined method Bireports::calculate_net_profit()", raised *after*
sixteen model queries have run. `financial()` is the BI module's front page.

★ **2 permission checks across 41 methods**, and both are the copy-pasted
`studentacademicreport()`/`printBalanceFeesByGroup()` pair gated by
`balance_fees_report` — the same pair that is the only check in
`Trialbalance.php`, `Incomestatement.php` and `Cashflowstatement.php`. **Four
controllers**, one dead pair, 39 of 41 BI methods unguarded.

Plus: **25 dead view files** (`new folder/` with 21, `financial/dashboard/` with
4) that nothing loads and some of which have diverged from the live copies by
over a thousand lines; `BireportsZ.php` declaring `class BIIreports`, so the
filename and class never match and CodeIgniter can never route to it; a sidebar
link to `dropoutvswellnessindex`, for which no method exists; `$data['title'] =
'uniform'` on **18 of 41** methods; **38 raw database queries inside BI view
templates**; and the whole suite spelled `learnerperfomance`.

Each test states the decision — Preserve, Improve or Deprecate — and proves the
decision, not the legacy behaviour.
"""

from datetime import date

import pytest

from apps.analytics.services import insight_service, kpi_service, trend_service

pytestmark = pytest.mark.django_db

BASE = "/api/v1/analytics"
WINDOW = "date_from=2026-01-01&date_to=2026-12-31"
FROM = date(2026, 1, 1)
TO = date(2026, 12, 31)


# --------------------------------------------- ★ a report is its own report


def test_parity_no_bi_report_is_a_copy_of_another(admin_client, year, make_learner):
    """
    ★ **Deprecate** MKS — the defect this module exists to fix.

    Nine BI views were `balanceshe.php` with two lines changed, so
    "Profitability Analysis" rendered a balance sheet. Here each endpoint
    returns its own shape, and none of them returns a balance sheet's.
    """
    make_learner()

    dashboard = admin_client.get(f"{BASE}/dashboard/?{WINDOW}").json()
    trend = admin_client.get(
        f"{BASE}/trend/?series=collections&{WINDOW}"
    ).json()
    analysis = admin_client.get(
        f"{BASE}/attendance-vs-performance/?{WINDOW}"
    ).json()

    assert set(dashboard) != set(trend) != set(analysis)
    for body in (dashboard, trend, analysis):
        for balance_sheet_key in (
            "total_assets", "total_liabilities", "total_equity",
            "retained_surplus", "assets", "liabilities",
        ):
            assert balance_sheet_key not in body


def test_parity_the_analytics_app_does_not_reach_into_the_balance_sheet():
    """
    ★ **Deprecate** MKS. `Bireports::profitability()` fetched the balance
    sheet's twelve datasets and handed them to a copy of the balance sheet view.
    """
    from apps.analytics import views

    source = open(views.__file__, encoding="utf-8").read()
    assert "balance_sheet" not in source
    assert "ledger_service" not in source


def test_parity_no_endpoint_calls_a_method_that_does_not_exist(
    admin_client, year, make_learner, mark_attendance, record_mark
):
    """
    ★ **Deprecate** MKS — the second defect.

    `financial()`, `outstanding_uniform()` and `fees_uniform()` call
    `$this->calculate_net_profit(...)`, defined only as a **private** method on
    the unrelated `Balancesheet` controller. In PHP that is a fatal error, and
    it is raised only *after* sixteen model queries have run — so the report
    does all its work and then dies.

    Python would raise the same way; this walks every endpoint to prove none
    does.
    """
    enrolment = make_learner()
    mark_attendance(enrolment, present=8, absent=2)
    record_mark(enrolment, 65)

    for path in (
        f"{BASE}/dashboard/?{WINDOW}",
        f"{BASE}/series/",
        f"{BASE}/trend/?series=collections&{WINDOW}",
        f"{BASE}/trend/?series=attendance&{WINDOW}",
        f"{BASE}/trend/?series=discipline&{WINDOW}",
        f"{BASE}/attendance-vs-performance/?{WINDOW}",
    ):
        assert admin_client.get(path).status_code == 200, path


# ------------------------------------------------------- ★ the permissions


def test_parity_every_bi_endpoint_is_permissioned(teacher_client, year):
    """
    ★ **Deprecate** MKS. 2 checks across 41 methods, and both on a copy-pasted
    pair belonging to the balance-fees report. 39 methods unguarded — including
    every one that showed collections, outstanding fees, exam results and
    discipline.
    """
    for path in (
        f"{BASE}/dashboard/?{WINDOW}",
        f"{BASE}/series/",
        f"{BASE}/trend/?series=attendance&{WINDOW}",
        f"{BASE}/attendance-vs-performance/?{WINDOW}",
    ):
        assert teacher_client.get(path).status_code == 403, path


def test_parity_the_bi_grant_is_not_a_back_door(
    bi_only_client, year, make_learner
):
    """
    ★ **Improve** MKS. Legacy had no BI permission at all in practice — the
    `transaction_report` code exists in the database and is **never checked**.

    Here `reporting.bi` opens the dashboard, and every figure on it is filtered
    again by the permission of the module it came from, so the BI grant reveals
    nothing on its own.
    """
    make_learner()

    response = bi_only_client.get(f"{BASE}/dashboard/?{WINDOW}")

    assert response.status_code == 200
    assert response.json()["kpis"] == []


def test_parity_every_kpi_declares_the_module_it_came_from(
    admin_user, year, make_learner
):
    """
    ★ **Improve** MKS. Legacy's BI figures were re-derived in view files from
    operational tables, so there was no module they belonged to and nothing to
    check them against.
    """
    make_learner()

    for kpi in kpi_service.dashboard(admin_user, date_from=FROM, date_to=TO)["kpis"]:
        assert kpi["module"], kpi["key"]


# ------------------------------------------------------------ ★ the series


def test_parity_a_trend_is_a_series_not_a_single_figure(admin_user, year):
    """
    ★ **Improve** MKS. All 41 BI methods took a date range and produced one
    number, so "is collection improving?" could only be answered by running the
    same screen twelve times.
    """
    result = trend_service.trend(
        admin_user, series="collections",
        date_from=date(2026, 1, 1), date_to=date(2026, 12, 31),
    )

    assert result["months"] == 12
    assert len(result["points"]) == 12


def test_parity_an_empty_month_is_a_point_not_a_gap(admin_user, year):
    """
    **Improve** MKS. A series that omits its empty months draws a chart that
    lies about time.
    """
    result = trend_service.trend(
        admin_user, series="discipline",
        date_from=date(2026, 1, 1), date_to=date(2026, 3, 31),
    )

    assert [p["month"] for p in result["points"]] == ["2026-01", "2026-02", "2026-03"]
    assert all(p["incidents"] == 0 for p in result["points"])


def test_parity_a_rate_without_a_denominator_is_not_zero(admin_user, year):
    """
    ★ **Improve** MKS. Legacy's figures were sums with no notion of a rate at
    all, so the question never arose — but a dashboard that reports 0%
    attendance for a month with no registers is worse than one that reports
    nothing.
    """
    result = trend_service.trend(
        admin_user, series="attendance",
        date_from=date(2026, 1, 1), date_to=date(2026, 2, 28),
    )

    for point in result["points"]:
        assert point["attendance_rate"] is None
        assert point["days_counted"] == 0


# ----------------------------------------------- ★ the one real analysis


def test_parity_a_correlation_carries_its_sample_size(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    """
    ★ **Improve** MKS. `lsa/attendancevspass.php` is one of only two BI views
    that is not a copy of the balance sheet, and the only one attempting a real
    analysis — but it would have drawn the chart over any sample at all.

    Here a coefficient below the floor is withheld and the reason is stated.
    """
    for i in range(4):
        enrolment = make_learner()
        mark_attendance(enrolment, present=5 + i, absent=10 - i)
        record_mark(enrolment, 30 + i * 4)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 4
    assert result["reportable"] is False
    assert result["coefficient"] is None
    assert str(insight_service.MINIMUM_SAMPLE) in result["interpretation"]


def test_parity_the_analysis_does_not_claim_causation(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    """
    **Improve** MKS. "Attendance vs pass rate" invites a causal reading. The
    wording here describes what happened and says so explicitly.
    """
    for i in range(12):
        enrolment = make_learner()
        present = 5 + i
        mark_attendance(enrolment, present=present, absent=max(0, 15 - present))
        record_mark(enrolment, 30 + i * 4)

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["reportable"] is True
    assert "not what caused it" in result["interpretation"]


def test_parity_a_missing_record_is_excluded_not_zeroed(
    admin_user, year, make_learner, mark_attendance, record_mark
):
    """
    ★ **Improve** MKS. Counting a learner with no register as 0% attendance
    would invent a relationship out of missing data — the same shape as legacy's
    `marks_obtained` defaulting to `0`, which module 6 recorded as making
    "absent" indistinguishable from "scored nothing".
    """
    counted = make_learner()
    mark_attendance(counted, present=10)
    record_mark(counted, 70)

    make_learner()  # no attendance, no marks

    result = insight_service.attendance_vs_performance(
        year=year, date_from=FROM, date_to=TO
    )

    assert result["sample"] == 1
    assert "left out rather than counted as zero" in result["excluded_note"]


# ------------------------------------------------- ★ nothing dead, nothing lost


def test_parity_there_is_no_dead_second_copy_of_the_views():
    """
    ★ **Deprecate** MKS. `application/views/BIreports/new folder/` holds **21**
    view files that nothing loads, and `financial/dashboard/` holds 4 more. Some
    are byte-identical to the live copies; `total_fees.php` and `sales.php` have
    diverged by over a thousand lines. A developer editing the wrong one changes
    nothing.

    The analytics app has one module, one service per question, and no
    alternates.
    """
    from pathlib import Path

    import apps.analytics as analytics

    root = Path(analytics.__file__).parent
    services = sorted(p.name for p in (root / "services").glob("*.py"))

    assert services == [
        "__init__.py", "breakdown_service.py", "insight_service.py",
        "kpi_service.py", "trend_service.py",
    ]
    assert not any(p.is_dir() and " " in p.name for p in root.rglob("*"))


def test_parity_every_endpoint_is_reachable(admin_client, year):
    """
    ★ **Deprecate** MKS. `BireportsZ.php` declares `class BIIreports` — three
    I's — so the filename and class never match and CodeIgniter can never route
    to it. The sidebar also links `dropoutvswellnessindex`, for which no method
    exists.

    Every route here is resolved from the URLconf, and module 26's catalogue
    walks them.
    """
    from django.urls import reverse

    for name in (
        "v1:analytics:dashboard",
        "v1:analytics:series",
        "v1:analytics:trend",
        "v1:analytics:attendance-vs-performance",
    ):
        assert reverse(name)


def test_parity_the_bi_reports_are_in_the_catalogue(admin_client, year):
    """
    ★ The catalogue built in module 26 now covers BI too, so a BI menu entry
    cannot outlive its endpoint either.
    """
    from apps.reporting.services import catalogue_service

    assert catalogue_service.broken_entries() == []

    groups = admin_client.get("/api/v1/reports/").json()
    bi = next(group for group in groups if group["key"] == "bi")
    keys = {report["key"] for report in bi["reports"]}

    assert keys == {"bi_dashboard", "bi_trends", "attendance_vs_performance"}


def test_parity_no_analytics_view_queries_from_a_template():
    """
    ★ **Deprecate** MKS. The BI views run **38 raw `$this->db->` queries**
    between them — `ipo/` 16, `dashboard/` 8, `financial/` 8, `uniform/` 6 —
    inside the template, across 37,399 lines of view code.
    """
    from apps.analytics import serializers, views

    for module in (views, serializers):
        source = open(module.__file__, encoding="utf-8").read()
        assert "objects.raw(" not in source
        assert "cursor()" not in source
