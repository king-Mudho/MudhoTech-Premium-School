import csv

from django.http import FileResponse, HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import ClassSection, Subject
from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.schoolsettings.models import AcademicYear

from .models import Homework, HomeworkEvaluation
from .serializers import (
    EvaluationSheetRowSerializer,
    HomeworkEvaluationSerializer,
    HomeworkSerializer,
    RecordEvaluationsSerializer,
)
from .services import homework_service


class HomeworkViewSet(viewsets.ModelViewSet):
    queryset = Homework.objects.select_related(
        "academic_year",
        "subject",
        "assigned_by__user",
        "class_section__class_level",
        "class_section__section",
    ).prefetch_related("evaluations")
    serializer_class = HomeworkSerializer
    permission_classes = [HasModulePermission]
    permission_module = "homework.assignment"
    filterset_fields = ("academic_year", "class_section", "subject", "is_active")
    search_fields = ("title", "description")
    ordering_fields = ("assigned_on", "due_on")
    permission_action_map = {"evaluations": "view", "evaluate": "change"}

    def _not_your_class(self, *, academic_year, class_section, subject):
        """BR-HW-007. None when the caller teaches this, else a 403."""
        if homework_service.may_manage(
            self.request.user,
            academic_year=academic_year,
            class_section=class_section,
            subject=subject,
        ):
            return None
        return build_error(
            "not_your_class",
            "You can set and mark homework only for a class and subject you teach.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    def _not_yours(self, homework):
        return self._not_your_class(
            academic_year=homework.academic_year,
            class_section=homework.class_section,
            subject=homework.subject,
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        denied = self._not_your_class(
            academic_year=data["academic_year"],
            class_section=data["class_section"],
            subject=data["subject"],
        )
        if denied:
            return denied
        try:
            homework = homework_service.assign_homework(
                academic_year=data["academic_year"],
                class_section=data["class_section"],
                subject=data["subject"],
                title=data["title"],
                description=data.get("description", ""),
                assigned_on=data.get("assigned_on"),
                due_on=data["due_on"],
                assigned_by=data.get("assigned_by") or getattr(request.user, "staff_profile", None),
                attachment=data.get("attachment"),
                user=request.user,
            )
        except homework_service.HomeworkError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(
            self.get_serializer(homework).data, status=status.HTTP_201_CREATED
        )

    def update(self, request, *args, **kwargs):
        homework = self.get_object()
        denied = self._not_yours(homework)
        if denied:
            return denied
        serializer = self.get_serializer(
            homework, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        changes = serializer.validated_data
        denied = self._not_your_class(
            academic_year=changes.get("academic_year", homework.academic_year),
            class_section=changes.get("class_section", homework.class_section),
            subject=changes.get("subject", homework.subject),
        )
        if denied:
            return denied
        try:
            homework_service.check_edit(homework=homework, changes=changes)
        except homework_service.HomeworkError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        serializer.save(updated_by=request.user)
        return Response(serializer.data)

    def destroy(self, request, *args, **kwargs):
        denied = self._not_yours(self.get_object())
        if denied:
            return denied
        return super().destroy(request, *args, **kwargs)

    @extend_schema(summary="Download the homework attachment", responses={200: None})
    @action(detail=True, methods=["get"], url_path="attachment")
    def download_attachment(self, request, pk=None):
        homework = self.get_object()
        if not homework.attachment:
            return build_error("not_found", "This homework has no attachment.", status_code=404)
        try:
            return FileResponse(homework.attachment.open("rb"), as_attachment=True,
                                filename=homework.attachment.name.rsplit("/", 1)[-1])
        except FileNotFoundError:
            return build_error("not_found", "The attachment file is unavailable.", status_code=404)

    @extend_schema(
        summary="Evaluation sheet — every learner, with their outcome if recorded",
        responses={200: EvaluationSheetRowSerializer(many=True)},
    )
    @action(detail=True, methods=["get"])
    def evaluations(self, request, pk=None):
        homework = self.get_object()
        rows = homework_service.evaluation_sheet(homework)
        return Response(
            [
                {
                    "enrolment": row["enrolment"].pk,
                    "learner_name": row["enrolment"].learner.full_name,
                    "admission_no": row["enrolment"].learner.admission_no,
                    "roll_no": row["enrolment"].roll_no,
                    "status": row["evaluation"].status if row["evaluation"] else None,
                    "remark": row["evaluation"].remark if row["evaluation"] else "",
                    "evaluated": row["evaluation"] is not None,
                }
                for row in rows
            ]
        )

    @extend_schema(
        summary="Record evaluations for a whole class",
        request=RecordEvaluationsSerializer,
        responses={200: dict},
    )
    @action(detail=True, methods=["post"])
    def evaluate(self, request, pk=None):
        homework = self.get_object()
        denied = self._not_yours(homework)
        if denied:
            return denied
        serializer = RecordEvaluationsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        evaluator = getattr(request.user, "staff_profile", None)
        try:
            result = homework_service.record_evaluations(
                homework=homework,
                entries=serializer.validated_data["entries"],
                evaluated_by=evaluator,
                user=request.user,
            )
        except homework_service.HomeworkError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(result)


class HomeworkEvaluationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = HomeworkEvaluation.objects.select_related(
        "homework", "enrolment__learner"
    )
    serializer_class = HomeworkEvaluationSerializer
    permission_classes = [HasModulePermission]
    permission_module = "homework.evaluation"
    filterset_fields = ("homework", "enrolment", "status")


class HomeworkReportView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "homework.evaluation"

    @extend_schema(
        summary="Homework completion rollup",
        parameters=[
            OpenApiParameter("academic_year", int, required=True),
            OpenApiParameter("class_section", int),
            OpenApiParameter("subject", int),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str, description="Set to 'csv' to download"),
        ],
        responses={200: dict},
    )
    def get(self, request):
        year_id = request.query_params.get("academic_year")
        if not year_id:
            return build_error("missing_parameter", "An academic_year is required.")

        year = AcademicYear.objects.filter(pk=year_id).first()
        if year is None:
            return build_error(
                "not_found",
                "Academic year not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        class_section = ClassSection.objects.filter(
            pk=request.query_params.get("class_section")
        ).first()
        subject = Subject.objects.filter(pk=request.query_params.get("subject")).first()

        dates = {}
        for name in ("date_from", "date_to"):
            raw = request.query_params.get(name)
            dates[name] = parse_date(raw) if raw else None
            if raw and dates[name] is None:
                return build_error("invalid_date", f"{name} must be YYYY-MM-DD.")

        rows = homework_service.homework_report(
            academic_year=year,
            class_section=class_section,
            subject=subject,
            date_from=dates["date_from"],
            date_to=dates["date_to"],
        )

        # NB: `export`, not `format` — DRF reserves `format` for content
        # negotiation and would 404 looking for a renderer.
        if request.query_params.get("export") == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = (
                'attachment; filename="homework-report.csv"'
            )
            writer = csv.writer(response)
            writer.writerow(
                [
                    "Title",
                    "Class",
                    "Subject",
                    "Assigned",
                    "Due",
                    "Expected",
                    "Evaluated",
                    "Complete",
                    "Completion %",
                ]
            )
            for row in rows:
                writer.writerow(
                    [
                        row["title"],
                        row["class_section"],
                        row["subject"],
                        row["assigned_on"],
                        row["due_on"],
                        row["expected"],
                        row["evaluated"],
                        row["complete"],
                        row["completion_rate"] if row["completion_rate"] is not None else "",
                    ]
                )
            return response

        return Response(rows)
