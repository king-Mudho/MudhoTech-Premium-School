"""
The BI endpoints over HTTP.

★ Every one is permissioned. `admin/BIreports.php` had 2 checks across 41
methods, and both were a copy-pasted pair belonging to another report.
"""

from datetime import date

import pytest

pytestmark = pytest.mark.django_db

BASE = "/api/v1/analytics"
WINDOW = "date_from=2026-01-01&date_to=2026-12-31"


# ------------------------------------------------------------- ★ dashboard


def test_the_dashboard(admin_client, year, make_learner):
    make_learner()

    response = admin_client.get(f"{BASE}/dashboard/?{WINDOW}")

    assert response.status_code == 200
    body = response.json()
    assert body["academic_year"] == "2026"
    keys = {kpi["key"] for kpi in body["kpis"]}
    assert "enrolled" in keys


def test_the_dashboard_defaults_its_dates(admin_client, year, make_learner):
    make_learner()

    response = admin_client.get(f"{BASE}/dashboard/")

    assert response.status_code == 200
    assert response.json()["date_to"]


def test_the_dashboard_rejects_a_backwards_range(admin_client, year):
    response = admin_client.get(
        f"{BASE}/dashboard/?date_from=2026-12-31&date_to=2026-01-01"
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "range_backwards"


def test_the_dashboard_rejects_a_bad_date(admin_client, year):
    response = admin_client.get(f"{BASE}/dashboard/?date_from=nonsense")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_date"


def test_the_dashboard_needs_a_current_year(admin_client, db, seeded):
    response = admin_client.get(f"{BASE}/dashboard/?{WINDOW}")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "no_current_year"


def test_a_teacher_cannot_open_the_dashboard(teacher_client, year):
    """`HasModulePermission` fails closed — legacy checked nothing."""
    assert teacher_client.get(f"{BASE}/dashboard/?{WINDOW}").status_code == 403


def test_an_anonymous_caller_is_refused(year):
    from rest_framework.test import APIClient

    response = APIClient().get(f"{BASE}/dashboard/?{WINDOW}")
    assert response.status_code in (401, 403)


def test_the_bi_grant_alone_reveals_no_figures(bi_only_client, year, make_learner):
    """
    ★ Holding `reporting.bi` opens the dashboard and shows nothing on it, because
    every KPI is additionally filtered by its own module's permission.
    """
    make_learner()

    response = bi_only_client.get(f"{BASE}/dashboard/?{WINDOW}")

    assert response.status_code == 200
    assert response.json()["kpis"] == []


# ---------------------------------------------------------------- ★ trends


def test_the_series_list(admin_client, year):
    response = admin_client.get(f"{BASE}/series/")

    assert response.status_code == 200
    keys = {row["key"] for row in response.json()}
    assert keys == {"collections", "attendance", "discipline"}


def test_the_series_list_is_narrowed_by_permission(bi_only_client, year):
    assert bi_only_client.get(f"{BASE}/series/").json() == []


def test_a_trend(admin_client, year):
    response = admin_client.get(
        f"{BASE}/trend/?series=collections&date_from=2026-01-01&date_to=2026-03-31"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["months"] == 3
    assert [p["month"] for p in body["points"]] == ["2026-01", "2026-02", "2026-03"]


def test_a_trend_needs_its_dates(admin_client, year):
    response = admin_client.get(f"{BASE}/trend/?series=collections")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "date_required"


def test_an_unknown_series_is_refused(admin_client, year):
    response = admin_client.get(f"{BASE}/trend/?series=vibes&{WINDOW}")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unknown_series"


def test_a_series_you_may_not_see_is_forbidden(bi_only_client, year):
    """403, not 400 — this is a permission answer, not a malformed request."""
    response = bi_only_client.get(f"{BASE}/trend/?series=collections&{WINDOW}")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "not_permitted"


def test_a_trend_as_csv(admin_client, year):
    response = admin_client.get(
        f"{BASE}/trend/?series=collections&{WINDOW}&export=csv"
    )

    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    text = response.content.decode()
    assert "Month" in text
    assert "2026-01" in text


def test_a_teacher_cannot_open_a_trend(teacher_client, year):
    assert (
        teacher_client.get(f"{BASE}/trend/?series=attendance&{WINDOW}").status_code
        == 403
    )


# ------------------------------------------ ★ attendance vs performance


def test_the_analysis(admin_client, year, make_learner, mark_attendance, record_mark):
    enrolment = make_learner()
    mark_attendance(enrolment, present=8, absent=2)
    record_mark(enrolment, 65)

    response = admin_client.get(f"{BASE}/attendance-vs-performance/?{WINDOW}")

    assert response.status_code == 200
    body = response.json()
    assert body["sample"] == 1
    assert body["reportable"] is False, "one learner is not a sample"
    # Rates are JSON numbers; only money is stringified (API_CONVENTIONS §8).
    assert body["rows"][0]["attendance_rate"] == 80.0


def test_the_analysis_reports_a_coefficient_with_enough_learners(
    admin_client, year, make_learner, mark_attendance, record_mark
):
    for i in range(12):
        enrolment = make_learner()
        present = 5 + i
        mark_attendance(enrolment, present=present, absent=max(0, 15 - present))
        record_mark(enrolment, 30 + i * 4)

    body = admin_client.get(
        f"{BASE}/attendance-vs-performance/?{WINDOW}"
    ).json()

    assert body["reportable"] is True
    assert body["coefficient"] > 0.9
    assert body["minimum_sample"] == 10


def test_the_analysis_narrows_to_a_class(
    admin_client, year, grade4, grade5, make_learner, mark_attendance, record_mark
):
    here = make_learner(class_section=grade4)
    mark_attendance(here, present=10)
    record_mark(here, 70)

    response = admin_client.get(
        f"{BASE}/attendance-vs-performance/?{WINDOW}&class_section={grade4.pk}"
    )

    assert response.status_code == 200
    assert response.json()["sample"] == 1


def test_an_unknown_class_section_is_refused(admin_client, year):
    response = admin_client.get(
        f"{BASE}/attendance-vs-performance/?{WINDOW}&class_section=999999"
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "unknown_class_section"


def test_the_analysis_as_csv(
    admin_client, year, make_learner, mark_attendance, record_mark
):
    enrolment = make_learner()
    mark_attendance(enrolment, present=10)
    record_mark(enrolment, 70)

    response = admin_client.get(
        f"{BASE}/attendance-vs-performance/?{WINDOW}&export=csv"
    )

    assert response.status_code == 200
    assert "ADM-BI-0001" in response.content.decode()


def test_the_analysis_needs_both_source_modules(bi_only_client, year):
    """
    ★ This joins attendance to marks, so it checks both — holding the BI grant
    is not holding either. Legacy's `attendancevspass` checked nothing.
    """
    response = bi_only_client.get(f"{BASE}/attendance-vs-performance/?{WINDOW}")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "source_not_permitted"


def test_learner_level_analysis_is_scoped_to_assigned_classes(teacher_client, year, grade4, grade5):
    from apps.academics.models import ClassTeacher
    from apps.accounts.models import PermissionModule, Role, RolePermission

    user = teacher_client.handler._force_user
    role = Role.objects.create(code="synthetic_bi_teacher", name="Synthetic BI teacher")
    RolePermission.objects.create(role=role, module=PermissionModule.objects.get(code="reporting.bi"), can_view=True)
    user.roles.add(role)
    ClassTeacher.objects.create(teacher=user, academic_year=year, class_section=grade4)
    url = f"{BASE}/attendance-vs-performance/?{WINDOW}"
    assert teacher_client.get(url).status_code == 403
    assert teacher_client.get(f"{url}&class_section={grade5.pk}").status_code == 403
    assert teacher_client.get(f"{url}&class_section={grade5.pk}&export=csv").status_code == 403
    assert teacher_client.get(f"{url}&class_section={grade4.pk}").status_code == 200


def test_a_teacher_cannot_open_the_analysis(teacher_client, year):
    assert (
        teacher_client.get(
            f"{BASE}/attendance-vs-performance/?{WINDOW}"
        ).status_code
        == 403
    )
