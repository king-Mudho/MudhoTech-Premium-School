from django.conf import settings
from django.db import connection
from django.http import FileResponse, Http404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from redis import Redis
from redis.exceptions import RedisError
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework import serializers
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.core.exceptions import build_error


class HealthView(APIView):
    """Liveness + dependency check for Postgres and Redis."""

    permission_classes = [AllowAny]

    @extend_schema(
        summary="Service health",
        responses={200: dict, 503: dict},
        auth=[],
    )
    def get(self, request):
        checks = {"database": "unknown", "redis": "unknown"}

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks["database"] = "ok"
        except Exception:  # noqa: BLE001 - health check reports, never raises
            checks["database"] = "error"

        try:
            Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2).ping()
            checks["redis"] = "ok"
        except (RedisError, OSError):
            checks["redis"] = "error"

        healthy = all(v == "ok" for v in checks.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )


class KnowledgeQuestionSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=1200, trim_whitespace=True)
    history = serializers.ListField(child=serializers.CharField(max_length=600, trim_whitespace=True), max_length=4, required=False, default=list)


class PersonalPortalView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="My learner or linked children", responses={200: dict, 403: dict})
    def get(self, request):
        from apps.core.services.personal_portal import personal_portal
        data = personal_portal(request.user)
        if data is None:
            return Response({"detail": "This portal is for learner and guardian accounts."}, status=status.HTTP_403_FORBIDDEN)
        return Response(data)


def _linked_learner(request, pk):
    from apps.core.services.personal_portal import linked_learners
    learners = linked_learners(request.user)
    learner = learners.filter(pk=pk).first() if learners is not None else None
    if learner is None:
        raise Http404
    return learner


class PersonalLearnerDetailsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Timetable and released exams for a linked learner", responses={200: dict, 404: dict})
    def get(self, request, pk):
        from apps.academics.models import TimetableSlot
        from django.db.models import F
        from apps.examinations.models import ExamResult
        from apps.learners.models import Enrolment
        learner = _linked_learner(request, pk)
        enrolment = (Enrolment.objects.filter(learner=learner, is_active=True, academic_year__is_current=True)
                     .select_related("academic_year", "class_section__class_level", "class_section__section").first())
        data = {"name": learner.full_name, "admission_no": learner.admission_no,
                "class_name": str(enrolment.class_section) if enrolment else None,
                "year": enrolment.academic_year.name if enrolment else None, "timetable": [], "exams": [],
                "can_view_statement": request.user.user_type == "guardian"}
        if enrolment:
            slots = TimetableSlot.objects.filter(allocation__class_section=enrolment.class_section,
                allocation__academic_year=enrolment.academic_year, allocation__is_active=True).select_related(
                "allocation__subject", "allocation__teacher").order_by("day_of_week", "start_time")
            data["timetable"] = [{"id": slot.id, "day": slot.get_day_of_week_display(),
                "start": slot.start_time.strftime("%H:%M"), "end": slot.end_time.strftime("%H:%M"),
                "subject": slot.allocation.subject.name, "teacher": slot.allocation.teacher.full_name,
                "room": slot.room} for slot in slots]
        exams = (ExamResult.objects.filter(enrolment__learner=learner, paper__exam__is_active=True,
                 paper__exam__is_published=True, paper__is_active=True,
                 paper__class_section=F("enrolment__class_section"),
                 paper__exam__academic_year=F("enrolment__academic_year"))
                 .values("paper__exam_id", "paper__exam__name", "paper__exam__academic_year__name",
                         "paper__exam__academic_year__start_date").distinct()
                 .order_by("-paper__exam__academic_year__start_date", "-paper__exam_id"))
        data["exams"] = [{"id": exam["paper__exam_id"], "name": exam["paper__exam__name"],
                          "year": exam["paper__exam__academic_year__name"]} for exam in exams]
        return Response(data)


class PersonalHistoryView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Paginated attendance or homework history for a linked learner", responses={200: dict, 400: dict, 404: dict})
    def get(self, request, pk):
        from django.db.models import Q
        from apps.attendance.models import LearnerAttendance
        from apps.core.pagination import DefaultPagination
        from apps.core.services.personal_portal import own_submission
        from apps.homework.models import Homework, HomeworkEvaluation, HomeworkSubmission
        from apps.learners.models import Enrolment
        learner = _linked_learner(request, pk)
        enrolments = list(Enrolment.objects.filter(learner=learner).select_related("academic_year"))
        kind = request.query_params.get("kind")
        paginator = DefaultPagination()
        if kind == "attendance":
            query = LearnerAttendance.objects.filter(enrolment__in=enrolments).select_related(
                "attendance_type", "enrolment__academic_year").order_by("-date", "-id")
            rows = paginator.paginate_queryset(query, request, view=self)
            data = [{"id": row.id, "date": row.date.isoformat(), "status": row.attendance_type.name,
                     "year": row.enrolment.academic_year.name} for row in rows]
        elif kind == "homework":
            clauses = Q(pk__in=[])
            for enrolment in enrolments:
                clauses |= Q(academic_year_id=enrolment.academic_year_id, class_section_id=enrolment.class_section_id)
            query = Homework.objects.filter(clauses, is_active=True, assigned_on__lte=timezone.localdate()).select_related(
                "subject", "academic_year").order_by("-assigned_on", "-id")
            rows = paginator.paginate_queryset(query, request, view=self)
            enrolment_by_pair = {(row.academic_year_id, row.class_section_id): row.id for row in enrolments}
            evaluations = {(row.homework_id, row.enrolment_id): row for row in HomeworkEvaluation.objects.filter(
                enrolment__in=enrolments, homework__in=rows)}
            submissions = {(item.homework_id, item.enrolment_id): item for item in HomeworkSubmission.objects.filter(enrolment__in=enrolments, homework__in=rows)}
            enrolment_by_id = {row.id: row for row in enrolments}
            data = []
            for row in rows:
                enrolment_id = enrolment_by_pair[(row.academic_year_id, row.class_section_id)]
                evaluation = evaluations.get((row.id, enrolment_id))
                enrolment = enrolment_by_id[enrolment_id]
                data.append({"id": row.id, "has_attachment": bool(row.attachment), "title": row.title, "subject": row.subject.name, "year": row.academic_year.name,
                    "instructions": row.description, "due_on": row.due_on.isoformat(),
                    "submitted": (row.id, enrolment_id) in submissions,
                    "own_submission": own_submission(request.user, learner, submissions.get((row.id, enrolment_id))),
                    "can_submit": request.user.user_type == "learner" and enrolment.is_active and enrolment.academic_year.is_current,
                    "status": evaluation.get_status_display() if evaluation else None})
        else:
            return build_error("invalid_history_kind", "Choose homework or attendance.", status_code=status.HTTP_400_BAD_REQUEST)
        return paginator.get_paginated_response(data)


class PersonalStatementView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Fee statement for a linked child", responses={200: dict, 404: dict})
    def get(self, request, pk):
        if request.user.user_type != "guardian":
            raise Http404
        from apps.billing.services.invoicing_service import learner_statement
        from apps.core.serialization import stringify_decimals
        return Response(stringify_decimals(learner_statement(learner=_linked_learner(request, pk))))


class PersonalReportCardView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Released report card for a linked learner", responses={200: dict, 404: dict})
    def get(self, request, pk, exam_id):
        from apps.core.serialization import stringify_decimals
        from apps.examinations.models import Exam
        from apps.examinations.services.marks_service import report_card
        from apps.learners.models import Enrolment
        learner = _linked_learner(request, pk)
        exam = Exam.objects.filter(pk=exam_id, is_active=True, is_published=True).first()
        if exam is None:
            raise Http404
        enrolment = Enrolment.objects.filter(learner=learner, academic_year=exam.academic_year,
            class_section__exam_papers__exam=exam, class_section__exam_papers__is_active=True,
            class_section__exam_papers__results__enrolment__learner=learner).select_related(
            "learner", "academic_year", "class_section__class_level", "class_section__section").distinct().first()
        if enrolment is None:
            raise Http404
        return Response(stringify_decimals(report_card(enrolment=enrolment, exam=exam)))


class PersonalHomeworkAttachmentView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Download an attachment for linked learner homework", responses={200: None, 404: dict})
    def get(self, request, pk):
        from django.db.models import Q
        from apps.core.services.personal_portal import linked_learners
        from apps.homework.models import Homework
        from apps.learners.models import Enrolment
        learners = linked_learners(request.user)
        if learners is None:
            raise Http404
        enrolments = Enrolment.objects.filter(learner__in=learners).values_list("academic_year_id", "class_section_id")
        allowed = Q(pk__in=[])
        for year_id, class_id in enrolments:
            allowed |= Q(academic_year_id=year_id, class_section_id=class_id)
        homework = Homework.objects.filter(allowed, pk=pk, is_active=True, assigned_on__lte=timezone.localdate()).first()
        if not homework or not homework.attachment:
            raise Http404
        try:
            return FileResponse(homework.attachment.open("rb"), as_attachment=True, filename=homework.attachment.name.rsplit("/", 1)[-1])
        except (OSError, ValueError):
            raise Http404


class KnowledgeAssistantView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "knowledge_assistant"

    @extend_schema(summary="Available product help", responses={200: dict})
    def get(self, request):
        from apps.core.services.knowledge_assistant import visible_guides
        return Response({
            "mode": "ai" if settings.KNOWLEDGE_AI_ENABLED and settings.KNOWLEDGE_AI_API_KEY else "guide",
            "topics": [{"title": item["title"], "path": item["path"]} for item in visible_guides(request.user)],
        })

    @extend_schema(summary="Ask the product knowledge assistant", request=KnowledgeQuestionSerializer, responses={200: dict})
    def post(self, request):
        from apps.core.services.knowledge_assistant import answer
        serializer = KnowledgeQuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(answer(serializer.validated_data["question"], request.user, serializer.validated_data["history"]))
