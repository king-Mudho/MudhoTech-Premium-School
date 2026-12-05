"""
The BI endpoints.

★ `admin/BIreports.php` carries **2 permission checks across 41 methods**, and
both are the copy-pasted `studentacademicreport()`/`printBalanceFeesByGroup()`
pair gated by `balance_fees_report` — the same pair that is also the only check
in `Trialbalance.php`, `Incomestatement.php` and `Cashflowstatement.php`. **39
of 41 BI methods are unguarded**, including every one that shows collections,
outstanding fees, exam results and discipline.

Here `reporting.bi` gates the module, and each figure is additionally filtered
by the permission of the module it came from — so holding `reporting.bi` does
not hand somebody the fee ledger.
"""

import csv

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.analytics.serializers import (
    AttendanceVsPerformanceSerializer,
    DashboardSerializer,
    SeriesSerializer,
    TrendSerializer,
)
from apps.analytics.services import (
    breakdown_service,
    insight_service,
    kpi_service,
    trend_service,
)
from apps.analytics.services.breakdown_service import BreakdownError
from apps.analytics.services.insight_service import InsightError
from apps.analytics.services.kpi_service import KpiError
from apps.analytics.services.trend_service import TrendError


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


def _date(request, name, *, required=False):
    raw = request.query_params.get(name)
    if not raw:
        if required:
            return None, build_error(
                "date_required", f"{name} is required.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return None, None
    parsed = parse_date(raw)
    if parsed is None:
        return None, build_error(
            "invalid_date", f"{name} must be YYYY-MM-DD.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return parsed, None


def _bad_request(exc):
    return build_error(exc.code, exc.message, status_code=status.HTTP_400_BAD_REQUEST)


class DashboardView(APIView):
    """
    ★ Headline numbers, each filtered by the permission of the module it came
    from. Legacy's BI dashboard checked nothing.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.bi"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
        ],
        responses=DashboardSerializer,
    )
    def get(self, request):
        date_from, error = _date(request, "date_from")
        if error:
            return error
        date_to, error = _date(request, "date_to")
        if error:
            return error

        try:
            result = kpi_service.dashboard(
                request.user, date_from=date_from, date_to=date_to
            )
        except KpiError as exc:
            return _bad_request(exc)
        return Response(stringify_decimals(result))


class SeriesListView(APIView):
    """Which trends this person may ask for."""

    permission_classes = [HasModulePermission]
    permission_module = "reporting.bi"
    permission_action_map = {"get": "view"}

    @extend_schema(responses=SeriesSerializer(many=True))
    def get(self, request):
        return Response(
            [
                {
                    "key": key,
                    "label": trend_service.SERIES[key]["label"],
                    "module": trend_service.SERIES[key]["module"],
                    "measures": list(trend_service.SERIES[key]["measures"]),
                }
                for key in trend_service.available_to(request.user)
            ]
        )


class TrendView(APIView):
    """
    ★ One measure, month by month.

    Legacy's 41 BI methods each produced a single figure for a window, so a
    trend could only be assembled by running the same screen twelve times.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.bi"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("series", str, required=True),
            OpenApiParameter("date_from", str, required=True),
            OpenApiParameter("date_to", str, required=True),
            OpenApiParameter("export", str),
        ],
        responses=TrendSerializer,
    )
    def get(self, request):
        date_from, error = _date(request, "date_from", required=True)
        if error:
            return error
        date_to, error = _date(request, "date_to", required=True)
        if error:
            return error

        try:
            result = trend_service.trend(
                request.user,
                series=request.query_params.get("series", ""),
                date_from=date_from,
                date_to=date_to,
            )
        except TrendError as exc:
            if exc.code == "not_permitted":
                return build_error(
                    exc.code, exc.message, status_code=status.HTTP_403_FORBIDDEN
                )
            return _bad_request(exc)

        if request.query_params.get("export") == "csv":
            measures = result["measures"]
            return _csv_response(
                f"trend-{result['series']}.csv",
                ["Month"] + [m.replace("_", " ").title() for m in measures],
                [
                    [point["month"]] + [point[m] for m in measures]
                    for point in result["points"]
                ],
            )
        return Response(stringify_decimals(result))


class BreakdownMeasuresView(APIView):
    """Which measures this person may break down by grade and class."""

    permission_classes = [HasModulePermission]
    permission_module = "reporting.bi"
    permission_action_map = {"get": "view"}

    @extend_schema(responses=dict)
    def get(self, request):
        from apps.academics.models import ClassLevel

        return Response({
            "measures": [
                {
                    "key": key,
                    "label": breakdown_service.MEASURES[key]["label"],
                    "unit": breakdown_service.MEASURES[key]["unit"],
                    "module": breakdown_service.MEASURES[key]["module"],
                }
                for key in breakdown_service.available_to(request.user)
            ],
            "grades": [
                {"id": pk, "label": name}
                for pk, name in ClassLevel.objects.filter(is_active=True)
                .order_by("sequence", "name")
                .values_list("pk", "name")
            ],
        })


class BreakdownView(APIView):
    """
    One measure at the school, grade or class level (BR-BI-006 to BR-BI-008),
    plus how its parts make up the whole.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.bi"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("measure", str, required=True),
            OpenApiParameter("level", str, description="school, grade or class"),
            OpenApiParameter("grade", int, description="Class level id, with level=class"),
            OpenApiParameter("date_from", str, required=True),
            OpenApiParameter("date_to", str, required=True),
            OpenApiParameter("export", str),
        ],
        responses=dict,
    )
    def get(self, request):
        date_from, error = _date(request, "date_from", required=True)
        if error:
            return error
        date_to, error = _date(request, "date_to", required=True)
        if error:
            return error
        raw_grade = request.query_params.get("grade") or None
        try:
            grade = int(raw_grade) if raw_grade is not None else None
        except ValueError:
            return build_error("invalid_grade", "grade must be a number.")

        try:
            result = breakdown_service.breakdown(
                request.user,
                measure=request.query_params.get("measure", ""),
                level=request.query_params.get("level", "grade"),
                grade=grade,
                date_from=date_from,
                date_to=date_to,
            )
        except BreakdownError as exc:
            if exc.code == "not_permitted":
                return build_error(exc.code, exc.message, status_code=status.HTTP_403_FORBIDDEN)
            return _bad_request(exc)

        if request.query_params.get("export") == "csv":
            fields = result["fields"]
            return _csv_response(
                f"breakdown-{result['measure']}-{result['level']}.csv",
                ["Group"] + [f.replace("_", " ").title() for f in fields],
                [[row["label"]] + [row[f] for f in fields] for row in result["groups"]],
            )
        return Response(stringify_decimals(result))


class AttendanceVsPerformanceView(APIView):
    """
    ★ Legacy's `attendancevspass`, rebuilt with its sample size attached.

    A correlation is a claim, and below a floor this endpoint reports the scatter
    and withholds the coefficient rather than printing a confident number over
    four learners.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.bi"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str, required=True),
            OpenApiParameter("date_to", str, required=True),
            OpenApiParameter("class_section", int),
            OpenApiParameter("export", str),
        ],
        responses=AttendanceVsPerformanceSerializer,
    )
    def get(self, request):
        from apps.academics.models import ClassSection
        from apps.schoolsettings.models import AcademicYear

        date_from, error = _date(request, "date_from", required=True)
        if error:
            return error
        date_to, error = _date(request, "date_to", required=True)
        if error:
            return error

        # Both source modules are checked as well as `reporting.bi`: this joins
        # attendance to marks, and holding the BI grant is not holding either.
        for module in ("attendance.report", "examinations.report_card"):
            if not (
                request.user.is_superuser
                or request.user.has_module_action(module, "view")
            ):
                return build_error(
                    "source_not_permitted",
                    f"This analysis reads {module}, which you cannot see.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )

        year = AcademicYear.objects.filter(is_current=True).first()
        if year is None:
            return build_error(
                "no_current_year",
                "No academic year is marked current. Set one in Settings.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        class_section = None
        raw = request.query_params.get("class_section")
        if raw:
            class_section = ClassSection.objects.filter(pk=raw).first()
            if class_section is None:
                return build_error(
                    "unknown_class_section",
                    "That class-section does not exist.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

        # This analysis contains identifiable learner-level results, not just
        # anonymous totals. Report-card access must not become a way around
        # the class assignment boundary through a custom BI role.
        from apps.examinations.services.marks_service import may_access_class_results
        may_see_all = request.user.is_superuser or request.user.has_module_action("examinations.exam", "approve")
        if not may_see_all and (
            class_section is None or not may_access_class_results(
                request.user, academic_year_id=year.pk, class_section_id=class_section.pk
            )
        ):
            return build_error("forbidden", "Select a class you are assigned to teach.",
                               status_code=status.HTTP_403_FORBIDDEN)

        try:
            result = insight_service.attendance_vs_performance(
                year=year,
                date_from=date_from,
                date_to=date_to,
                class_section=class_section,
            )
        except InsightError as exc:
            return _bad_request(exc)

        if request.query_params.get("export") == "csv":
            return _csv_response(
                "attendance-vs-performance.csv",
                ["Admission no", "Learner", "Class", "Attendance %",
                 "Average score %", "Results", "Days counted"],
                [
                    [r["admission_no"], r["learner"], r["class_section"],
                     r["attendance_rate"], r["average_score"],
                     r["results_counted"], r["days_counted"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))
