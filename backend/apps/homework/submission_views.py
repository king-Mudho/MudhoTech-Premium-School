"""Student submissions and teacher access, scoped to enrolment and allocation."""
import logging

from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import SubjectAllocation
from apps.core.pagination import DefaultPagination
from apps.core.exceptions import build_error
from apps.downloads.services.download_service import DownloadError, validate_upload
from apps.homework.models import Homework, HomeworkSubmission
from apps.learners.models import Enrolment

logger = logging.getLogger(__name__)


class SubmitHomeworkSerializer(serializers.Serializer):
    answer = serializers.CharField(required=False, allow_blank=True, max_length=10000)
    attachment = serializers.FileField(required=False, allow_null=True)

    def validate_attachment(self, value):
        if value:
            try:
                validate_upload(filename=value.name, size_bytes=value.size)
            except DownloadError as exc:
                raise serializers.ValidationError(exc.message) from exc
        return value

    def validate(self, attrs):
        if not attrs.get("answer", "").strip() and not attrs.get("attachment"):
            raise serializers.ValidationError("Enter an answer or attach a file.")
        return attrs


def _teacher_can_review(user, homework):
    if not user.has_module_action("homework.evaluation", "view"):
        return False
    if user.is_superuser or user.has_module_action("homework.evaluation", "approve"):
        return True
    return SubjectAllocation.objects.filter(teacher=user, academic_year=homework.academic_year,
        class_section=homework.class_section, subject=homework.subject, is_active=True).exists()


def _student_enrolment(user, homework):
    if user.user_type != "learner":
        return None
    return Enrolment.objects.filter(learner__user=user, learner__is_active=True, is_active=True,
        academic_year__is_current=True, academic_year=homework.academic_year, class_section=homework.class_section).first()


def _submission_data(submission):
    return {"id": submission.id, "homework": submission.homework_id,
            "learner": submission.enrolment.learner.full_name, "answer": submission.answer,
            "has_attachment": bool(submission.attachment), "submitted_at": submission.created_at.isoformat()}


def _cleanup_failed_upload(submission):
    if submission and submission.attachment and submission.attachment._committed:
        try:
            submission.attachment.delete(save=False)
        except Exception:
            # Preserve the original error and avoid logging private filenames.
            logger.warning("Unable to clean up a failed homework upload")


class HomeworkSubmitView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Submit work for a current class assignment", request=SubmitHomeworkSerializer, responses={201: dict, 404: dict, 409: dict})
    def post(self, request, pk):
        homework = Homework.objects.filter(pk=pk, is_active=True, assigned_on__lte=timezone.localdate()).first()
        enrolment = _student_enrolment(request.user, homework) if homework else None
        if enrolment is None:
            raise Http404
        serializer = SubmitHomeworkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        submission = None
        ready_to_commit = False
        try:
            with transaction.atomic():
                if HomeworkSubmission.objects.filter(homework=homework, enrolment=enrolment).exists():
                    return build_error("already_submitted", "Work has already been submitted.", status_code=status.HTTP_409_CONFLICT)
                # Win the database uniqueness race before writing an uploaded
                # file. Otherwise a losing concurrent insert leaves an orphan.
                submission = HomeworkSubmission.objects.create(homework=homework, enrolment=enrolment,
                    answer=serializer.validated_data.get("answer", "").strip(),
                    created_by=request.user, updated_by=request.user)
                attachment = serializer.validated_data.get("attachment")
                if attachment:
                    submission.attachment.save(attachment.name, attachment, save=True)
                ready_to_commit = True
        except IntegrityError:
            if ready_to_commit:
                if submission and submission.attachment:
                    logger.warning("Homework upload commit outcome is uncertain; retain the file for review")
                raise
            _cleanup_failed_upload(submission)
            if HomeworkSubmission.objects.filter(homework=homework, enrolment=enrolment).exists():
                return build_error("already_submitted", "Work has already been submitted.", status_code=status.HTTP_409_CONFLICT)
            raise
        except Exception:
            if not ready_to_commit:
                _cleanup_failed_upload(submission)
            elif submission and submission.attachment:
                logger.warning("Homework upload commit outcome is uncertain; retain the file for review")
            raise
        return Response(_submission_data(submission), status=status.HTTP_201_CREATED)


class HomeworkSubmissionsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Review submissions for an allocated class", responses={200: dict, 404: dict})
    def get(self, request, pk):
        homework = Homework.objects.filter(pk=pk).first()
        if not homework or not _teacher_can_review(request.user, homework):
            raise Http404
        query = HomeworkSubmission.objects.filter(homework=homework).select_related("enrolment__learner")
        paginator = DefaultPagination()
        rows = paginator.paginate_queryset(query, request, view=self)
        return paginator.get_paginated_response([_submission_data(row) for row in rows])


class HomeworkSubmissionFileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(summary="Download a submitted file", responses={200: None, 404: dict})
    def get(self, request, pk):
        submission = HomeworkSubmission.objects.select_related("homework", "enrolment__learner").filter(pk=pk).first()
        if not submission or not submission.attachment:
            raise Http404
        own = request.user.user_type == "learner" and submission.enrolment.learner.user_id == request.user.pk and submission.enrolment.learner.is_active
        if not own and not _teacher_can_review(request.user, submission.homework):
            raise Http404
        try:
            return FileResponse(submission.attachment.open("rb"), as_attachment=True, filename=submission.attachment.name.rsplit("/", 1)[-1])
        except (OSError, ValueError):
            raise Http404
