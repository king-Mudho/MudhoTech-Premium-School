"""Permission-checked private admission document upload and retrieval."""
import logging

from django.db import transaction
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.downloads.services.download_service import DownloadError, validate_upload
from apps.learners.models import AdmissionApplication, AdmissionDocument

logger = logging.getLogger(__name__)


class AdmissionDocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)

    class Meta:
        model = AdmissionDocument
        fields = ("id", "application", "document_type", "title", "file", "created_at", "verified_at", "verified_by")
        read_only_fields = ("created_at", "verified_at", "verified_by")

    def validate_file(self, value):
        try:
            validate_upload(filename=value.name, size_bytes=value.size)
        except DownloadError as exc:
            raise serializers.ValidationError(exc.message) from exc
        return value


class AdmissionDocumentViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AdmissionDocument.objects.select_related("application")
    serializer_class = AdmissionDocumentSerializer
    permission_classes = [HasModulePermission]
    permission_module = "learners.document"
    permission_action_map = {"upload": "add", "download": "view", "verify": "change"}
    filterset_fields = ("application",)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not request.user.has_module_action("learners.enrolment", "view"):
            raise PermissionDenied("Admission access is required.")

    @action(detail=False, methods=["post"])
    def upload(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        document = None
        ready_to_commit = False
        try:
            with transaction.atomic():
                application = AdmissionApplication.objects.select_for_update().get(pk=serializer.validated_data["application"].pk)
                if application.status != AdmissionApplication.Status.DRAFT:
                    return build_error("conflict", "Documents may only be uploaded to a draft application.", status_code=409)
                # Reserve the row before writing the file so a failed insert
                # cannot leave an unreferenced private upload.
                document = AdmissionDocument.objects.create(application=application,
                    document_type=serializer.validated_data["document_type"], title=serializer.validated_data["title"],
                    file="", created_by=request.user, updated_by=request.user)
                upload = serializer.validated_data["file"]
                document.file.save(upload.name, upload, save=True)
                ready_to_commit = True
        except Exception:
            if document and document.file and document.file._committed:
                if ready_to_commit:
                    logger.warning("Admission upload commit outcome is uncertain; retain the file for review")
                else:
                    try:
                        document.file.delete(save=False)
                    except Exception:
                        logger.warning("Unable to clean up a failed admission upload")
            raise
        return Response(self.get_serializer(document).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        document = self.get_object()
        try:
            return FileResponse(document.file.open("rb"), as_attachment=True, filename=document.file.name.rsplit("/", 1)[-1])
        except (OSError, ValueError):
            raise Http404

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        if not request.user.has_module_action("learners.enrolment", "approve"):
            raise PermissionDenied("Admission approval permission is required.")
        with transaction.atomic():
            document = AdmissionDocument.objects.select_for_update().get(pk=self.get_object().pk)
            if document.verified_at:
                return build_error("conflict", "The document has already been verified.", status_code=409)
            try:
                exists = bool(document.file) and document.file.storage.exists(document.file.name)
            except (OSError, ValueError, SuspiciousFileOperation):
                return build_error("document_storage_unavailable", "Document storage is unavailable. Try again later.", status_code=503)
            if not exists:
                return build_error("document_missing", "The document file is unavailable and cannot be verified.", status_code=409)
            document.verified_by = request.user
            document.verified_at = timezone.now()
            document.updated_by = request.user
            document.save(update_fields=("verified_by", "verified_at", "updated_by", "updated_at"))
        return Response(self.get_serializer(document).data)
