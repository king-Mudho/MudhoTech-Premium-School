import csv

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.discipline.models import Incident, IncidentCategory, IncidentType
from apps.discipline.serializers import (
    AddActionSerializer,
    DisciplineFollowUpRowSerializer,
    GuardianInformedSerializer,
    IncidentActionSerializer,
    IncidentCategorySerializer,
    IncidentLogRowSerializer,
    IncidentSerializer,
    IncidentTypeSerializer,
    LearnerRecordRowSerializer,
    LogIncidentSerializer,
    ResolveIncidentSerializer,
    TypeSummaryRowSerializer,
    WithdrawIncidentSerializer,
)
from apps.discipline.services import discipline_service
from apps.discipline.services.discipline_service import DisciplineError


def _error(exc: DisciplineError):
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
        raise DisciplineError("not_found", f"That {label} does not exist.")
    return obj


def _optional(model, pk, label):
    return _lookup(model, pk, label) if pk else None


def _own_classes(request):
    """
    The caller's own (class-section, year) pairs, when they ask to be narrowed
    to them (BR-DIS-005). Pairs, not sections: sections are reused every year.
    """
    if request.query_params.get("mine") != "true":
        return None
    return discipline_service.own_classes(request.user)


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class IncidentCategoryViewSet(AuditedViewSet):
    queryset = IncidentCategory.objects.all()
    serializer_class = IncidentCategorySerializer
    permission_module = "discipline.incident_type"
    search_fields = ("name",)
    filterset_fields = ("is_active",)

    def destroy(self, request, *args, **kwargs):
        category = self.get_object()
        if category.types.exists():
            return build_error(
                "category_has_types",
                f"{category.name} has incident types and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class IncidentTypeViewSet(AuditedViewSet):
    """
    ★ Behind `discipline.incident_type` — a code MKS checked correctly and never
    created, so the check could not succeed for anyone.
    """

    queryset = IncidentType.objects.select_related("category")
    serializer_class = IncidentTypeSerializer
    permission_module = "discipline.incident_type"
    search_fields = ("name", "category__name")
    filterset_fields = ("category", "default_severity", "is_active")
    ordering_fields = ("name",)

    def destroy(self, request, *args, **kwargs):
        incident_type = self.get_object()
        if incident_type.incidents.exists():
            return build_error(
                "type_has_incidents",
                f"{incident_type.label} has incidents logged against it and "
                "cannot be deleted. Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class IncidentViewSet(viewsets.ModelViewSet):
    """
    Incidents.

    ★ MKS's controller was correct and unreachable: `incident` was checked seven
    times and never existed as a permission, so every check denied everyone and
    the module opened only for Super Admin — via a comparison on the role's
    *name*.
    """

    queryset = Incident.objects.select_related(
        "learner", "incident_type__category", "class_section", "reported_by",
        "reported_to", "resolved_by",
    ).prefetch_related("actions__taken_by")
    serializer_class = IncidentSerializer
    permission_classes = [HasModulePermission]
    permission_module = "discipline.incident"
    search_fields = (
        "reference", "learner__first_name", "learner__last_name",
        "learner__admission_no", "description",
    )
    filterset_fields = (
        "learner", "incident_type", "severity", "status", "class_section",
        "academic_year",
    )
    ordering_fields = ("occurred_on", "severity")
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {
        "add_action": "change",
        "guardian_informed": "change",
        # Closing an incident settles a behaviour record.
        "resolve": "approve",
        "withdraw": "approve",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        open_only = self.request.query_params.get("open")
        if open_only == "true":
            queryset = queryset.filter(status__in=("open", "in_progress"))
        elif open_only == "false":
            queryset = queryset.exclude(status__in=("open", "in_progress"))

        classes = _own_classes(self.request)
        if classes is not None:
            queryset = discipline_service.in_classes(queryset, classes)
        return queryset

    def update(self, request, *args, **kwargs):
        """BR-DIS-007. Only an open incident is edited, under the rules of logging."""
        incident = self.get_object()
        serializer = self.get_serializer(
            incident, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        try:
            discipline_service.check_edit(
                incident=incident, changes=serializer.validated_data
            )
        except DisciplineError as exc:
            return _error(exc)
        serializer.save(updated_by=request.user)
        return Response(IncidentSerializer(incident).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("open", str),
            OpenApiParameter("mine", bool, description="Only my class-sections."),
        ],
        request=LogIncidentSerializer,
        responses=IncidentSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = LogIncidentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.academics.models import ClassSection
        from apps.learners.models import Learner
        from apps.schoolsettings.models import AcademicYear
        from apps.staff.models import StaffProfile

        try:
            incident = discipline_service.log_incident(
                learner=_lookup(Learner, data["learner"], "learner"),
                incident_type=_lookup(
                    IncidentType, data["incident_type"], "incident type"
                ),
                academic_year=_lookup(
                    AcademicYear, data["academic_year"], "academic year"
                ),
                description=data["description"],
                occurred_on=data.get("occurred_on"),
                severity=data.get("severity"),
                class_section=_optional(
                    ClassSection, data.get("class_section"), "class-section"
                ),
                location=data.get("location", ""),
                reported_by=_optional(
                    StaffProfile, data.get("reported_by"), "staff member"
                ),
                reported_to=_optional(
                    StaffProfile, data.get("reported_to"), "staff member"
                ),
                user=request.user,
            )
        except DisciplineError as exc:
            return _error(exc)
        return Response(
            IncidentSerializer(incident).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=AddActionSerializer, responses=IncidentActionSerializer)
    @action(detail=True, methods=["post"], url_path="actions")
    def add_action(self, request, pk=None):
        """
        ★ Record a step taken. Legacy had one `action_taken` column that each
        edit overwrote, so only the most recent handling survived.
        """
        serializer = AddActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.staff.models import StaffProfile

        try:
            entry = discipline_service.add_action(
                incident=self.get_object(),
                action=data["action"],
                taken_on=data.get("taken_on"),
                detail=data.get("detail", ""),
                taken_by=_optional(
                    StaffProfile, data.get("taken_by"), "staff member"
                ),
                user=request.user,
            )
        except DisciplineError as exc:
            return _error(exc)
        return Response(
            IncidentActionSerializer(entry).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=ResolveIncidentSerializer, responses=IncidentSerializer)
    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        """Close it, saying how it ended."""
        serializer = ResolveIncidentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.staff.models import StaffProfile

        try:
            incident = discipline_service.resolve_incident(
                incident=self.get_object(),
                outcome=data.get("outcome", ""),
                resolved_on=data.get("resolved_on"),
                resolved_by=_optional(
                    StaffProfile, data.get("resolved_by"), "staff member"
                ),
                user=request.user,
            )
        except DisciplineError as exc:
            return _error(exc)
        return Response(IncidentSerializer(incident).data)

    @extend_schema(request=WithdrawIncidentSerializer, responses=IncidentSerializer)
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        """
        ★ A report made in error is withdrawn, and says why. Legacy's
        `delete_incident_report($id)` removed the row.
        """
        serializer = WithdrawIncidentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            incident = discipline_service.withdraw_incident(
                incident=self.get_object(),
                reason=serializer.validated_data["reason"],
                user=request.user,
            )
        except DisciplineError as exc:
            return _error(exc)
        return Response(IncidentSerializer(incident).data)

    @extend_schema(request=GuardianInformedSerializer, responses=IncidentSerializer)
    @action(detail=True, methods=["post"], url_path="guardian-informed")
    def guardian_informed(self, request, pk=None):
        """Legacy had nowhere to record that the guardian had been told."""
        serializer = GuardianInformedSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            incident = discipline_service.record_guardian_informed(
                incident=self.get_object(),
                informed_on=serializer.validated_data.get("informed_on"),
                user=request.user,
            )
        except DisciplineError as exc:
            return _error(exc)
        return Response(IncidentSerializer(incident).data)


class IncidentLogView(APIView):
    """
    What has been logged.

    ★ MKS's `incident_reports_list()` had a correct `incident can_view` check
    that nobody could satisfy, so the screen was Super-Admin-only and unnarrowed.
    `?mine=true` narrows it to the caller's own class-sections.
    """

    permission_classes = [HasModulePermission]
    permission_module = "discipline.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("class_section", int),
            OpenApiParameter("severity", str),
            OpenApiParameter("status", str),
            OpenApiParameter("mine", bool, description="Only my class-sections."),
            OpenApiParameter("export", str),
        ],
        responses=IncidentLogRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        from apps.academics.models import ClassSection

        result = discipline_service.incident_log(
            date_from=date_from,
            date_to=date_to,
            class_section=ClassSection.objects.filter(
                pk=request.query_params.get("class_section")
            ).first(),
            severity=request.query_params.get("severity"),
            status=request.query_params.get("status"),
            classes=_own_classes(request),
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "incident-log.csv",
                ["Reference", "Admission no", "Name", "Class", "Category", "Type",
                 "Severity", "Occurred", "Status", "Reported by",
                 "Guardian informed"],
                [
                    [r["reference"], r["admission_no"], r["name"],
                     r["class_section"], r["category"], r["type"],
                     r["severity_display"], r["occurred_on"], r["status_display"],
                     r["reported_by"], r["guardian_informed_on"] or ""]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class FollowUpsView(APIView):
    """
    Serious and critical incidents nobody has closed.

    Legacy had no severity at all, so this question could not be asked.
    """

    permission_classes = [HasModulePermission]
    permission_module = "discipline.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("mine", bool, description="Only my class-sections."),
            OpenApiParameter("export", str),
        ],
        responses=DisciplineFollowUpRowSerializer(many=True),
    )
    def get(self, request):
        result = discipline_service.follow_ups_due(classes=_own_classes(request))
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "discipline-follow-ups.csv",
                ["Reference", "Admission no", "Name", "Type", "Severity",
                 "Occurred", "Days open", "Guardian informed"],
                [
                    [r["reference"], r["admission_no"], r["name"], r["type"],
                     r["severity_display"], r["occurred_on"], r["days_open"],
                     "yes" if r["guardian_informed"] else ""]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class LearnerRecordView(APIView):
    """
    A learner's behaviour record, with every action taken on every incident.

    ★ Legacy overwrote `action_taken` on each edit, so only the most recent
    handling survived.
    """

    permission_classes = [HasModulePermission]
    permission_module = "discipline.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("learner", int, required=True)],
        responses=LearnerRecordRowSerializer(many=True),
    )
    def get(self, request):
        from apps.learners.models import Learner

        learner = Learner.objects.filter(
            pk=request.query_params.get("learner")
        ).first()
        if learner is None:
            return build_error(
                "learner_required", "Pass ?learner=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            stringify_decimals(discipline_service.learner_record(learner=learner))
        )


class TypeSummaryView(APIView):
    """How many of each kind, and how many are still open."""

    permission_classes = [HasModulePermission]
    permission_module = "discipline.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=TypeSummaryRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = discipline_service.summary_by_type(
            date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "discipline-summary.csv",
                ["Category", "Type", "Default severity", "Total", "Open", "Closed"],
                [
                    [r["category"], r["name"], r["default_severity"], r["total"],
                     r["open"], r["closed"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", "", "", result["total"], "", ""]],
            )
        return Response(stringify_decimals(result))
