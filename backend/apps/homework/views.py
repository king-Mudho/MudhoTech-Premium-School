import csv

from django.http import FileResponse, HttpResponse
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

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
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

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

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

        rows = homework_service.homework_report(
            academic_year=year,
            class_section=class_section,
            subject=subject,
            date_from=request.query_params.get("date_from"),
            date_to=request.query_params.get("date_to"),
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
