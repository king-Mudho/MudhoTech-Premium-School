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
from apps.medical.models import (
    AccessAction,
    AllergyType,
    MedicalAccessLog,
    MedicalAlert,
    MedicalPractitioner,
    MedicalRecord,
)
from apps.medical.serializers import (
    AccessReportRowSerializer,
    AllergyTypeSerializer,
    FollowUpRowSerializer,
    MedicalAccessLogSerializer,
    MedicalAlertSerializer,
    MedicalHistoryRowSerializer,
    MedicalPractitionerSerializer,
    MedicalRecordSerializer,
    RaiseAlertSerializer,
    RecordConsultationSerializer,
    StaffAlertRowSerializer,
    WithdrawAlertSerializer,
)
from apps.medical.services import medical_service
from apps.medical.services.medical_service import MedicalError


def _error(exc: MedicalError):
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
        raise MedicalError("not_found", f"That {label} does not exist.")
    return obj


def _log_learner_accesses(user, learner_ids, action, note):
    """Record each learner whose clinical information is returned."""
    MedicalAccessLog.objects.bulk_create([
        MedicalAccessLog(user=user, learner_id=learner_id, action=action, note=note)
        for learner_id in set(learner_ids)
    ], batch_size=500)


def _limited_alert_learner_ids(user):
    """Read-only alert users may see only their current assigned pupils."""
    from apps.academics.models import ClassTeacher, SubjectAllocation
    from apps.learners.models import Enrolment

    class_teacher_ids = ClassTeacher.objects.filter(
        teacher=user, academic_year__is_current=True,
    ).values("class_section_id")
    subject_class_ids = SubjectAllocation.objects.filter(
        teacher=user, academic_year__is_current=True, is_active=True,
    ).values("class_section_id")
    from django.db.models import Q
    return Enrolment.objects.filter(
        Q(class_section_id__in=class_teacher_ids) | Q(class_section_id__in=subject_class_ids),
        academic_year__is_current=True, is_active=True,
    ).values("learner_id")


def _can_manage_alerts(user):
    return user.is_superuser or user.has_module_action("medical.alert", "change")


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class MedicalPractitionerViewSet(AuditedViewSet):
    queryset = MedicalPractitioner.objects.all()
    serializer_class = MedicalPractitionerSerializer
    permission_module = "medical.practitioner"
    search_fields = ("name", "practice_name")
    filterset_fields = ("is_active",)
    ordering_fields = ("name",)

    def destroy(self, request, *args, **kwargs):
        """
        ★ Deleting a practitioner deletes a practitioner.

        In MKS, `Medical::delete()` called `departments_model->remove($id)` —
        `DELETE FROM fd_department WHERE id = $id`. The practitioner survived and
        a department did not.
        """
        practitioner = self.get_object()
        if practitioner.records.exists():
            return build_error(
                "practitioner_has_records",
                f"{practitioner.name} is on medical records and cannot be "
                "deleted. Deactivate them instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class AllergyTypeViewSet(AuditedViewSet):
    queryset = AllergyType.objects.all()
    serializer_class = AllergyTypeSerializer
    permission_module = "medical.allergy"
    search_fields = ("name",)
    filterset_fields = ("is_active",)
    ordering_fields = ("name",)

    def destroy(self, request, *args, **kwargs):
        allergy = self.get_object()
        if allergy.alerts.exists():
            return build_error(
                "allergy_in_use",
                f"{allergy.name} is on learners' alerts and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class MedicalAlertViewSet(viewsets.ModelViewSet):
    """
    Standing alerts — the safety-critical layer.

    ★ Separate from `MedicalRecord` on purpose. `medical.alert` says what staff
    must act on; `medical.record` is the clinical detail, and reading one is
    logged.
    """

    queryset = MedicalAlert.objects.select_related("learner", "allergy_type")
    serializer_class = MedicalAlertSerializer
    permission_classes = [HasModulePermission]
    permission_module = "medical.alert"
    search_fields = (
        "learner__first_name", "learner__last_name", "learner__admission_no",
        "summary",
    )
    filterset_fields = ("learner", "kind", "severity", "is_active")
    ordering_fields = ("severity", "starts_on")
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {"withdraw": "change"}

    def get_queryset(self):
        queryset = super().get_queryset()
        if not _can_manage_alerts(self.request.user):
            allowed = _limited_alert_learner_ids(self.request.user)
            queryset = queryset.filter(pk__in=medical_service.active_alerts(staff_visible_only=True).values("pk"), learner_id__in=allowed)
        return queryset

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @extend_schema(request=RaiseAlertSerializer, responses=MedicalAlertSerializer)
    def create(self, request, *args, **kwargs):
        serializer = RaiseAlertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            alert = medical_service.raise_alert(
                learner=_lookup(Learner, data["learner"], "learner"),
                kind=data["kind"],
                summary=data["summary"],
                severity=data.get("severity", "moderate"),
                allergy_type=(
                    _lookup(AllergyType, data["allergy_type"], "allergy")
                    if data.get("allergy_type")
                    else None
                ),
                action_required=data.get("action_required", ""),
                medication_location=data.get("medication_location", ""),
                starts_on=data.get("starts_on"),
                ends_on=data.get("ends_on"),
                user=request.user,
            )
        except MedicalError as exc:
            return _error(exc)
        return Response(
            MedicalAlertSerializer(alert).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=WithdrawAlertSerializer, responses=MedicalAlertSerializer)
    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        """Stand an alert down. It stops appearing; it is not destroyed."""
        serializer = WithdrawAlertSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            alert = medical_service.withdraw_alert(
                alert=self.get_object(),
                ended_on=serializer.validated_data.get("ended_on"),
                user=request.user,
            )
        except MedicalError as exc:
            return _error(exc)
        return Response(MedicalAlertSerializer(alert).data)


class MedicalRecordViewSet(viewsets.ModelViewSet):
    """
    Clinical records.

    ★ Behind `medical.record`, which a class teacher does not hold, and every
    read is logged. In MKS this sat behind the Academics `class` code, creating
    a record happened inside a `can_view`-gated `index()`, and `edit()` had no
    check at all.
    """

    queryset = MedicalRecord.objects.select_related(
        "learner", "practitioner", "alert"
    )
    serializer_class = MedicalRecordSerializer
    permission_classes = [HasModulePermission]
    permission_module = "medical.record"
    search_fields = (
        "learner__first_name", "learner__last_name", "learner__admission_no",
        "condition",
    )
    filterset_fields = ("learner", "practitioner", "recorded_on")
    ordering_fields = ("recorded_on", "follow_up_on")
    http_method_names = ["get", "post", "patch", "head", "options"]

    def perform_update(self, serializer):
        record = serializer.save(updated_by=self.request.user)
        # BR-MED-003. The response carries the whole record back.
        medical_service.log_access(
            user=self.request.user,
            learner=record.learner,
            action=AccessAction.EDIT_RECORD,
            record=record,
        )

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        records = list(page if page is not None else queryset)
        _log_learner_accesses(request.user, (record.learner_id for record in records), AccessAction.LIST_RECORDS, "Clinical record list")
        data = self.get_serializer(records, many=True).data
        return self.get_paginated_response(data) if page is not None else Response(data)

    def retrieve(self, request, *args, **kwargs):
        """BR-MED-003 — reading one clinical record is an access."""
        record = self.get_object()
        medical_service.log_access(
            user=request.user,
            learner=record.learner,
            action=AccessAction.VIEW_RECORD,
            record=record,
        )
        return Response(MedicalRecordSerializer(record).data)

    @extend_schema(
        request=RecordConsultationSerializer, responses=MedicalRecordSerializer
    )
    def create(self, request, *args, **kwargs):
        serializer = RecordConsultationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            record = medical_service.record_consultation(
                learner=_lookup(Learner, data["learner"], "learner"),
                condition=data["condition"],
                recorded_on=data.get("recorded_on"),
                practitioner=(
                    _lookup(
                        MedicalPractitioner, data["practitioner"], "practitioner"
                    )
                    if data.get("practitioner")
                    else None
                ),
                alert=(
                    _lookup(MedicalAlert, data["alert"], "alert")
                    if data.get("alert")
                    else None
                ),
                duration=data.get("duration", ""),
                symptoms=data.get("symptoms", ""),
                treatment=data.get("treatment", ""),
                outcome=data.get("outcome", ""),
                follow_up_on=data.get("follow_up_on"),
                reported_by=data.get("reported_by", ""),
                user=request.user,
            )
        except MedicalError as exc:
            return _error(exc)
        return Response(
            MedicalRecordSerializer(record).data, status=status.HTTP_201_CREATED
        )


class StaffAlertsView(APIView):
    """
    ★ **The screen this module exists for.**

    What a class teacher is shown: severe and life-threatening alerts, the
    one-line summary, and what to do — for the learners in their own classes.
    Not the condition history, not the practitioner, not the clinical notes.

    MKS gated the whole undifferentiated record on the Academics `class`
    permission, which meant a teacher either saw everything or nothing.
    """

    permission_classes = [HasModulePermission]
    permission_module = "medical.alert"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("class_section", int),
            OpenApiParameter("as_of", str),
            OpenApiParameter(
                "mine", bool, description="Only learners in my class-sections."
            ),
            OpenApiParameter("export", str),
        ],
        responses=StaffAlertRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        from apps.academics.models import ClassSection
        from apps.academics.services import structure_service

        class_ids = None
        if request.query_params.get("mine") == "true":
            class_ids = list(
                structure_service.own_class_sections(request.user).values_list(
                    "id", flat=True
                )
            )

        result = medical_service.staff_alerts(
            class_section=ClassSection.objects.filter(
                pk=request.query_params.get("class_section")
            ).first(),
            class_ids=class_ids,
            as_of=as_of,
            learner_ids=None if _can_manage_alerts(request.user) else _limited_alert_learner_ids(request.user),
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "medical-alerts.csv",
                ["Admission no", "Name", "Kind", "Severity", "Summary",
                 "Action required", "Medication kept"],
                [
                    [r["admission_no"], r["name"], r["kind"], r["severity_display"],
                     r["summary"], r["action_required"], r["medication_location"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class LearnerHistoryView(APIView):
    """
    A learner's clinical history — and a log entry saying who asked for it.
    """

    permission_classes = [HasModulePermission]
    permission_module = "medical.record"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("learner", int, required=True)],
        responses=MedicalHistoryRowSerializer(many=True),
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
            stringify_decimals(
                medical_service.learner_history(learner=learner, user=request.user)
            )
        )


class FollowUpsView(APIView):
    """
    Consultations whose follow-up date has arrived.

    Legacy had nowhere to put a follow-up date, so nothing could chase one.
    """

    permission_classes = [HasModulePermission]
    permission_module = "medical.record"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("as_of", str), OpenApiParameter("export", str)],
        responses=FollowUpRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        result = medical_service.follow_ups_due(as_of=as_of)
        exporting = request.query_params.get("export") == "csv"
        _log_learner_accesses(
            request.user, (row["learner"] for row in result["rows"]),
            AccessAction.EXPORT if exporting else AccessAction.LIST_RECORDS,
            "Follow-up export" if exporting else "Follow-up list",
        )
        if exporting:
            return _csv_response(
                "medical-follow-ups.csv",
                ["Admission no", "Name", "Condition", "Recorded", "Follow up",
                 "Days overdue", "Practitioner"],
                [
                    [r["admission_no"], r["name"], r["condition"], r["recorded_on"],
                     r["follow_up_on"], r["days_overdue"], r["practitioner"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class AccessLogView(APIView):
    """
    ★ Who has looked at health data.

    The report legacy could not produce, because it recorded nothing — no
    `created_at`, no `updated_at`, and no notion of a read at all.
    """

    permission_classes = [HasModulePermission]
    permission_module = "medical.access_log"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("learner", int),
            OpenApiParameter("user", int),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=AccessReportRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        from apps.accounts.models import User
        from apps.learners.models import Learner

        result = medical_service.access_report(
            learner=Learner.objects.filter(
                pk=request.query_params.get("learner")
            ).first(),
            user=User.objects.filter(pk=request.query_params.get("user")).first(),
            date_from=date_from,
            date_to=date_to,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "medical-access-log.csv",
                ["When", "User", "Learner", "Admission no", "Action", "Note"],
                [
                    [r["accessed_at"], r["user"], r["learner"], r["admission_no"],
                     r["action"], r["note"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))
