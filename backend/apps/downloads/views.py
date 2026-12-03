import csv

from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.downloads.models import Download, DownloadCategory
from apps.downloads.serializers import (
    DownloadCategorySerializer,
    DownloadSerializer,
    NeverFetchedRowSerializer,
    ShareDownloadSerializer,
    UsageRowSerializer,
)
from apps.downloads.services import download_service
from apps.downloads.services.download_service import DownloadError


def _error(exc: DownloadError):
    return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)


def _date_param(request, name):
    raw = request.query_params.get(name)
    if not raw:
        return None, None
    parsed = parse_date(raw)
    if parsed is None:
        return None, build_error(
            "invalid_date",
            f"{name} must be YYYY-MM-DD.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return parsed, None


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


def _lookup(model, pk, label):
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise DownloadError("not_found", f"That {label} does not exist.")
    return obj


class DownloadCategoryViewSet(viewsets.ModelViewSet):
    queryset = DownloadCategory.objects.all()
    serializer_class = DownloadCategorySerializer
    permission_classes = [HasModulePermission]
    permission_module = "downloads.content"
    search_fields = ("name",)
    filterset_fields = ("is_active",)
    ordering_fields = ("sequence", "name")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        category = self.get_object()
        if category.downloads.exists():
            return build_error(
                "category_has_downloads",
                f"{category.name} has files in it and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class DownloadViewSet(viewsets.ModelViewSet):
    """
    The download centre.

    ★ **The list is narrowed by the same rule that guards the file.** Legacy had
    two controllers — `admin/Content.php` (4 checks across 13 methods, with
    `index()`'s commented out) and `user/Content.php` (**none across 7**) — each
    with its own idea of who could see what, and a `download()` in both that
    checked nothing at all.
    """

    serializer_class = DownloadSerializer
    permission_classes = [HasModulePermission]
    permission_module = "downloads.content"
    search_fields = ("title", "note", "original_name")
    filterset_fields = ("category", "visibility", "is_active")
    ordering_fields = ("title", "created_at", "download_count")
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {
        # Fetching a file needs only the right to see the centre; who may see
        # *which* file is decided by the service.
        "fetch": "view",
        "withdraw": "change",
    }

    def get_queryset(self):
        """
        ★ BR-DWN-002 — one place decides what somebody may see, and the list and
        the file agree because they ask the same question.

        Somebody who administers the centre sees withdrawn and not-yet-open
        files too, because that is the screen they manage them from;
        `?available=true` narrows to what is actually being offered today. For
        a reader the parameter changes nothing — they are never shown a file
        that is not being offered.
        """
        return download_service.visible_to(
            self.request.user,
            include_unavailable=self.request.query_params.get("available") != "true",
        )

    @extend_schema(
        parameters=[OpenApiParameter("available", str)],
        request=ShareDownloadSerializer,
        responses=DownloadSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = ShareDownloadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.academics.models import ClassSection
        from apps.accounts.models import Role

        try:
            download = download_service.share(
                title=data["title"],
                category=_lookup(DownloadCategory, data["category"], "category"),
                file=data["file"],
                visibility=data.get("visibility"),
                roles=list(Role.objects.filter(pk__in=data.get("roles", []))),
                class_sections=list(
                    ClassSection.objects.filter(
                        pk__in=data.get("class_sections", [])
                    )
                ),
                note=data.get("note", ""),
                available_from=data.get("available_from"),
                available_until=data.get("available_until"),
                user=request.user,
            )
        except DownloadError as exc:
            return _error(exc)
        return Response(
            DownloadSerializer(download).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(responses={200: None})
    @action(detail=True, methods=["get"])
    def fetch(self, request, pk=None):
        """
        ★ Take the file.

        Legacy's `download($file)` ignored its own parameter, read the filename
        from `$this->uri->segment(7)`, concatenated it into a path, and checked
        **nothing**. Here the file is found by its primary key, the caller is
        checked against the same rule that built the list, and the fetch is
        recorded.
        """
        download = Download.objects.filter(pk=pk).first()
        if download is None:
            return build_error(
                "not_found", "That download does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if not download_service.may_fetch(request.user, download):
            return build_error(
                "not_shared_with_you",
                "That file has not been shared with you.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        try:
            opened_file = download.file.open("rb")
        except FileNotFoundError:
            return build_error(
                "file_missing", "This file is unavailable. Please contact the school.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        except (OSError, ValueError, SuspiciousFileOperation):
            return build_error(
                "storage_unavailable", "The file service is unavailable. Please try again later.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            download_service.record_fetch(download=download, user=request.user)
        except Exception:
            opened_file.close()
            raise
        return FileResponse(
            opened_file,
            as_attachment=True,
            filename=download.original_name or download.file.name.rsplit("/", 1)[-1],
        )

    @extend_schema(request=None, responses=DownloadSerializer)
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        """Stop offering a file, without destroying the record that it existed."""
        try:
            download = download_service.withdraw(
                download=self.get_object(), user=request.user
            )
        except DownloadError as exc:
            return _error(exc)
        return Response(DownloadSerializer(download).data)


class UsageReportView(APIView):
    """
    What is being downloaded, and how much.

    ★ Legacy recorded nothing — `download()` wrote no trace — so a school could
    not say who had taken a file or how often one was used.
    """

    permission_classes = [HasModulePermission]
    permission_module = "downloads.content"
    permission_action_map = {"get": "change"}

    @extend_schema(
        parameters=[
            OpenApiParameter("category", int),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=UsageRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = download_service.usage_report(
            category=DownloadCategory.objects.filter(
                pk=request.query_params.get("category")
            ).first(),
            date_from=date_from,
            date_to=date_to,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "download-usage.csv",
                ["Title", "Category", "Visibility", "Size", "Uploaded by",
                 "Shared on", "Fetches", "People", "Available"],
                [
                    [r["title"], r["category"], r["visibility_display"],
                     r["size_bytes"], r["uploaded_by"], r["shared_on"],
                     r["fetches"], r["people"], "yes" if r["is_available"] else ""]
                    for r in result["rows"]
                ]
                + [["TOTAL", "", "", "", "", "", result["total_fetches"], "", ""]],
            )
        return Response(stringify_decimals(result))


class NeverFetchedView(APIView):
    """Files nobody has taken — useful for pruning a centre nobody reads."""

    permission_classes = [HasModulePermission]
    permission_module = "downloads.content"
    permission_action_map = {"get": "change"}

    @extend_schema(
        parameters=[OpenApiParameter("category", int), OpenApiParameter("export", str)],
        responses=NeverFetchedRowSerializer(many=True),
    )
    def get(self, request):
        result = download_service.never_fetched(
            category=DownloadCategory.objects.filter(
                pk=request.query_params.get("category")
            ).first()
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "never-fetched.csv",
                ["Title", "Category", "Shared on", "Days since"],
                [
                    [r["title"], r["category"], r["shared_on"], r["days_since"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))
