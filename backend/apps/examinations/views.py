import csv

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import ClassSection, SubjectAllocation
from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.learners.models import Enrolment

from .models import Exam, ExamPaper, ExamResult
from .serializers import (
    ExamPublicationSerializer,
    ExamPaperSerializer,
    ExamResultSerializer,
    ExamSerializer,
    MarksSheetRowSerializer,
    RecordMarksSerializer,
)
from .services import marks_service


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class ExamViewSet(AuditedViewSet):
    queryset = Exam.objects.select_related("academic_year", "term").prefetch_related(
        "papers"
    )
    serializer_class = ExamSerializer
    permission_module = "examinations.exam"
    filterset_fields = ("academic_year", "term", "is_published", "is_active")
    search_fields = ("name",)
    permission_action_map = {"publish": "approve", "results": "view"}

    def perform_update(self, serializer):
        # ModelSerializer.save() writes every model field. Re-read under a lock
        # so an ordinary edit cannot overwrite a publication made after its
        # initial read with a stale is_published value.
        with transaction.atomic():
            serializer.instance = Exam.objects.select_for_update().get(pk=serializer.instance.pk)
            serializer.save(updated_by=self.request.user)

    @extend_schema(
        summary="Publish or unpublish an exam",
        request=ExamPublicationSerializer,
        responses={200: ExamSerializer},
    )
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        """
        BR-EXM-010. Publishing is an approval-grade action: it makes results
        visible on report cards.
        """
        publish_value = request.data.get("is_published", True)
        if not isinstance(publish_value, bool):
            return build_error("validation_error", "Publication status must be true or false.",
                               {"is_published": ["Provide a JSON boolean."]})
        exam = self.get_object()
        exam.is_published = publish_value
        exam.updated_by = request.user
        exam.save(update_fields=["is_published", "updated_by", "updated_at"])
        return Response(self.get_serializer(exam).data)

    @extend_schema(
        summary="Ranked class results for this exam",
        parameters=[OpenApiParameter("class_section", int, required=True)],
        responses={200: dict},
    )
    @action(detail=True, methods=["get"])
    def results(self, request, pk=None):
        exam = self.get_object()
        class_section = ClassSection.objects.filter(
            pk=request.query_params.get("class_section")
        ).first()
        if class_section is None:
            return build_error("missing_parameter", "A valid class_section is required.")

        if not marks_service.may_access_class_results(request.user, academic_year_id=exam.academic_year_id,
                                                      class_section_id=class_section.pk):
            return build_error("forbidden", "You are not assigned to this class.", status_code=status.HTTP_403_FORBIDDEN)

        rows = marks_service.class_results(exam=exam, class_section=class_section)

        if request.query_params.get("export") == "csv":
            response = HttpResponse(content_type="text/csv")
            response["Content-Disposition"] = 'attachment; filename="class-results.csv"'
            writer = csv.writer(response)
            writer.writerow(
                ["Position", "Roll", "Admission No", "Learner", "Obtained", "Possible", "%", "Grade"]
            )
            for row in rows:
                writer.writerow(
                    [
                        row["position"] or "",
                        row["roll_no"],
                        row["admission_no"],
                        row["learner"],
                        row["total_obtained"],
                        row["total_possible"],
                        row["percentage"] if row["percentage"] is not None else "",
                        row["grade"] or "",
                    ]
                )
            return response

        return Response(stringify_decimals(rows))


class ExamPaperViewSet(AuditedViewSet):
    queryset = ExamPaper.objects.select_related(
        "exam", "subject", "class_section__class_level", "class_section__section"
    ).prefetch_related("results")
    serializer_class = ExamPaperSerializer
    permission_module = "examinations.schedule"
    filterset_fields = ("exam", "class_section", "subject", "is_active")
    ordering_fields = ("date_of_exam",)
    permission_action_map = {"marks_sheet": "view", "record_marks": "change"}
    #: Marks entry lives on this viewset for URL convenience, but it is governed
    #: by `examinations.mark` — the permission a teacher actually holds. Scheduling
    #: papers (examinations.schedule) is a separate, more restricted concern.
    permission_module_map = {
        "marks_sheet": "examinations.mark",
        "record_marks": "examinations.mark",
    }

    @extend_schema(
        summary="Marks sheet — every learner, with their result if entered",
        responses={200: MarksSheetRowSerializer(many=True)},
    )
    @action(detail=True, methods=["get"], url_path="marks")
    def marks_sheet(self, request, pk=None):
        paper = self.get_object()
        if not marks_service.may_access_paper_marks(request.user, paper):
            return build_error("forbidden", "You are not allocated to this paper.", status_code=status.HTTP_403_FORBIDDEN)
        rows = marks_service.marks_sheet(paper)
        return Response(
            [
                {
                    "enrolment": row["enrolment"].pk,
                    "learner_name": row["enrolment"].learner.full_name,
                    "admission_no": row["enrolment"].learner.admission_no,
                    "roll_no": row["enrolment"].roll_no,
                    "marks_obtained": (
                        str(row["result"].marks_obtained)
                        if row["result"] and row["result"].marks_obtained is not None
                        else None
                    ),
                    "was_present": row["result"].was_present if row["result"] else True,
                    "note": row["result"].note if row["result"] else "",
                    "marked": row["result"] is not None,
                }
                for row in rows
            ]
        )

    @extend_schema(
        summary="Record marks for a whole paper",
        request=RecordMarksSerializer,
        responses={200: dict},
    )
    @action(detail=True, methods=["post"], url_path="marks/record")
    def record_marks(self, request, pk=None):
        paper = self.get_object()
        if not marks_service.may_access_paper_marks(request.user, paper):
            return build_error("forbidden", "You are not allocated to this paper.", status_code=status.HTTP_403_FORBIDDEN)
        serializer = RecordMarksSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = marks_service.record_marks(
                paper=paper,
                entries=serializer.validated_data["entries"],
                user=request.user,
            )
        except marks_service.ExaminationError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
        return Response(result)


class ExamResultViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ExamResult.objects.select_related(
        "paper__subject", "paper__exam", "enrolment__learner"
    )
    serializer_class = ExamResultSerializer
    permission_classes = [HasModulePermission]
    permission_module = "examinations.mark"
    filterset_fields = ("paper", "enrolment", "paper__exam", "was_present")

    def get_queryset(self):
        queryset = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated:
            return queryset.none()
        if user.is_superuser or user.has_module_action("examinations.exam", "approve"):
            return queryset
        allocations = SubjectAllocation.objects.filter(
            teacher=user, is_active=True,
            academic_year_id=OuterRef("paper__exam__academic_year_id"),
            class_section_id=OuterRef("paper__class_section_id"),
            subject_id=OuterRef("paper__subject_id"),
        )
        return queryset.filter(Exists(allocations))


class ReportCardView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "examinations.report_card"

    @extend_schema(
        summary="Report card for one learner and exam",
        parameters=[
            OpenApiParameter("enrolment", int, required=True),
            OpenApiParameter("exam", int, required=True),
        ],
        responses={200: dict},
    )
    def get(self, request):
        enrolment_id = request.query_params.get("enrolment")
        exam_id = request.query_params.get("exam")
        if not (enrolment_id and exam_id):
            return build_error(
                "missing_parameter", "Both enrolment and exam are required."
            )

        enrolment = Enrolment.objects.select_related(
            "learner", "class_section__class_level", "class_section__section"
        ).filter(pk=enrolment_id).first()
        exam = Exam.objects.select_related("academic_year", "term").filter(
            pk=exam_id
        ).first()
        if enrolment is None or exam is None or enrolment.academic_year_id != exam.academic_year_id:
            return build_error(
                "not_found",
                "Learner enrolment or exam not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        if not marks_service.may_access_class_results(request.user, academic_year_id=exam.academic_year_id,
                                                      class_section_id=enrolment.class_section_id):
            return build_error("forbidden", "You are not assigned to this class.", status_code=status.HTTP_403_FORBIDDEN)

        try:
            card = marks_service.report_card(enrolment=enrolment, exam=exam)
            return Response(stringify_decimals(card))
        except marks_service.ExaminationError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)
