import csv

from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import ClassSection
from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.learners.models import Enrolment
from apps.schoolsettings.models import AcademicYear

from .models import AttendanceType, LearnerAttendance, StaffAttendance
from .serializers import (
    AttendanceTypeSerializer,
    LearnerAttendanceSerializer,
    MarkHolidaySerializer,
    MarkRegisterSerializer,
    MarkStaffRegisterSerializer,
    RegisterRowSerializer,
    StaffAttendanceSerializer,
)
from .services import attendance_service


def _resolve(year_id, class_section_id):
    """Fetch the year and class-section, or return an error response."""
    year = AcademicYear.objects.filter(pk=year_id).first()
    class_section = ClassSection.objects.filter(pk=class_section_id).first()
    if year is None or class_section is None:
        return None, None, build_error(
            "not_found",
            "Academic year or class-section not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return year, class_section, None


def _not_your_class(request, year, class_section):
    """BR-ATT-008. None when this user may take the register, else a 403."""
    if attendance_service.may_take_register(
        request.user, academic_year=year, class_section=class_section
    ):
        return None
    return build_error(
        "not_your_class",
        "You can take the register only for a class you teach this year.",
        status_code=status.HTTP_403_FORBIDDEN,
    )


class AttendanceTypeViewSet(viewsets.ModelViewSet):
    queryset = AttendanceType.objects.all()
    serializer_class = AttendanceTypeSerializer
    permission_classes = [HasModulePermission]
    permission_module = "attendance.learner"
    filterset_fields = ("applies_to", "is_active")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class LearnerRegisterView(APIView):
    """The register sheet: every enrolled learner with their mark, if taken."""

    permission_classes = [HasModulePermission]
    permission_module = "attendance.learner"

    @extend_schema(
        summary="Class register for a date",
        parameters=[
            OpenApiParameter("academic_year", int, required=True),
            OpenApiParameter("class_section", int, required=True),
            OpenApiParameter("date", str, required=True),
        ],
        responses={200: RegisterRowSerializer(many=True)},
    )
    def get(self, request):
        year_id = request.query_params.get("academic_year")
        class_section_id = request.query_params.get("class_section")
        date = request.query_params.get("date")
        if not (year_id and class_section_id and date):
            return build_error(
                "missing_parameter",
                "academic_year, class_section and date are all required.",
            )

        year, class_section, error = _resolve(year_id, class_section_id)
        if error:
            return error
        denied = _not_your_class(request, year, class_section)
        if denied:
            return denied

        rows = attendance_service.class_register(
            academic_year=year, class_section=class_section, date=date
        )
        return Response(
            [
                {
                    "enrolment": row["enrolment"].pk,
                    "learner_id": row["enrolment"].learner_id,
                    "learner_name": row["enrolment"].learner.full_name,
                    "admission_no": row["enrolment"].learner.admission_no,
                    "roll_no": row["enrolment"].roll_no,
                    "attendance_type": row["mark"].attendance_type_id if row["mark"] else None,
                    "attendance_code": row["mark"].attendance_type.code if row["mark"] else None,
                    "remark": row["mark"].remark if row["mark"] else "",
                    "marked": row["mark"] is not None,
                }
                for row in rows
            ]
        )


class MarkRegisterView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "attendance.learner"
    permission_action_map = {None: "add"}

    @extend_schema(
        summary="Save a class register",
        request=MarkRegisterSerializer,
        responses={200: dict},
    )
    def post(self, request):
        serializer = MarkRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        year, class_section, error = _resolve(
            data["academic_year"], data["class_section"]
        )
        if error:
            return error
        denied = _not_your_class(request, year, class_section)
        if denied:
            return denied

        try:
            result = attendance_service.mark_learner_register(
                academic_year=year,
                class_section=class_section,
                date=data["date"],
                entries=data["entries"],
                user=request.user,
            )
        except attendance_service.AttendanceError as exc:
            return build_error(exc.code, exc.message)

        # BR-ATT-006: guardian notification dispatch lands with the Messaging
        # module; the newly-absent list is returned so nothing is lost meanwhile.
        return Response(result)


class MarkHolidayView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "attendance.learner"
    permission_action_map = {None: "add"}

    @extend_schema(
        summary="Mark a whole class as on holiday",
        request=MarkHolidaySerializer,
        responses={200: dict},
    )
    def post(self, request):
        serializer = MarkHolidaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        year, class_section, error = _resolve(
            data["academic_year"], data["class_section"]
        )
        if error:
            return error
        denied = _not_your_class(request, year, class_section)
        if denied:
            return denied

        try:
            result = attendance_service.mark_class_holiday(
                academic_year=year,
                class_section=class_section,
                date=data["date"],
                remark=data.get("remark", ""),
                user=request.user,
            )
        except attendance_service.AttendanceError as exc:
            return build_error(exc.code, exc.message)
        return Response(result)


class LearnerAttendanceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LearnerAttendance.objects.select_related(
        "attendance_type",
        "enrolment__learner",
        "enrolment__class_section__class_level",
        "enrolment__class_section__section",
    )
    serializer_class = LearnerAttendanceSerializer
    permission_classes = [HasModulePermission]
    permission_module = "attendance.learner"
    filterset_fields = {
        "enrolment": ["exact"],
        "enrolment__academic_year": ["exact"],
        "enrolment__class_section": ["exact"],
        "attendance_type": ["exact"],
        "date": ["exact", "gte", "lte"],
    }
    ordering_fields = ("date",)


class StaffAttendanceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StaffAttendance.objects.select_related("attendance_type", "staff__user")
    serializer_class = StaffAttendanceSerializer
    permission_classes = [HasModulePermission]
    permission_module = "attendance.staff"
    filterset_fields = {
        "staff": ["exact"],
        "attendance_type": ["exact"],
        "date": ["exact", "gte", "lte"],
    }
    ordering_fields = ("date",)


class MarkStaffRegisterView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "attendance.staff"
    permission_action_map = {None: "add"}

    @extend_schema(
        summary="Save the staff register",
        request=MarkStaffRegisterSerializer,
        responses={200: dict},
    )
    def post(self, request):
        serializer = MarkStaffRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            result = attendance_service.mark_staff_register(
                date=data["date"], entries=data["entries"], user=request.user
            )
        except attendance_service.AttendanceError as exc:
            return build_error(exc.code, exc.message)
        return Response(result)


class LearnerAttendanceSummaryView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "attendance.report"

    @extend_schema(
        summary="Attendance totals and rate for one enrolment",
        parameters=[
            OpenApiParameter("enrolment", int, required=True),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
        ],
        responses={200: dict},
    )
    def get(self, request):
        enrolment_id = request.query_params.get("enrolment")
        if not enrolment_id:
            return build_error("missing_parameter", "An enrolment is required.")

        enrolment = Enrolment.objects.filter(pk=enrolment_id).first()
        if enrolment is None:
            return build_error(
                "not_found", "Enrolment not found.", status_code=status.HTTP_404_NOT_FOUND
            )

        return Response(
            attendance_service.learner_attendance_summary(
                enrolment=enrolment,
                date_from=request.query_params.get("date_from"),
                date_to=request.query_params.get("date_to"),
            )
        )


class ClassAttendanceReportView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "attendance.report"

    @extend_schema(
        summary="Daily attendance rollup for a class",
        parameters=[
            OpenApiParameter("academic_year", int, required=True),
            OpenApiParameter("class_section", int, required=True),
            OpenApiParameter("date_from", str, required=True),
            OpenApiParameter("date_to", str, required=True),
            OpenApiParameter("export", str, description="Set to 'csv' to download"),
        ],
        responses={200: dict},
    )
    def get(self, request):
        year_id = request.query_params.get("academic_year")
        class_section_id = request.query_params.get("class_section")
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")
        if not (year_id and class_section_id and date_from and date_to):
            return build_error(
                "missing_parameter",
                "academic_year, class_section, date_from and date_to are all required.",
            )

        year, class_section, error = _resolve(year_id, class_section_id)
        if error:
            return error

        rows = attendance_service.class_attendance_summary(
            academic_year=year,
            class_section=class_section,
            date_from=date_from,
            date_to=date_to,
        )

        # NB: not "format" — DRF reserves that for content negotiation, so
        # ?format=csv would 404 looking for a renderer that does not exist.
        if request.query_params.get("export") == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = (
                'attachment; filename="attendance-report.csv"'
            )
            writer = csv.writer(response)
            writer.writerow(["Date", "Present", "Absent", "Total"])
            for row in rows:
                writer.writerow(
                    [row["date"], row["present"], row["absent"], row["total"]]
                )
            return response

        return Response(rows)
