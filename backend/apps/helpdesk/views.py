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
from apps.helpdesk.models import (
    Complaint,
    ComplaintType,
    Enquiry,
    PhoneCall,
    PostalItem,
    ReferenceSource,
    VisitPurpose,
    VisitorLog,
)
from apps.helpdesk.serializers import (
    ActivityNoteSerializer,
    AddNoteSerializer,
    AssignSerializer,
    CallSummaryRowSerializer,
    CloseEnquirySerializer,
    ComplaintSerializer,
    ComplaintTypeSerializer,
    EnquirySerializer,
    EnquirySummaryRowSerializer,
    LogComplaintSerializer,
    LogEnquirySerializer,
    OnSiteRowSerializer,
    OpenTicketRowSerializer,
    PhoneCallSerializer,
    PostalItemSerializer,
    PostalRegisterRowSerializer,
    ReferenceSourceSerializer,
    ResolveComplaintSerializer,
    SignInSerializer,
    SignOutSerializer,
    VisitPurposeSerializer,
    VisitorLogSerializer,
)
from apps.helpdesk.services import frontoffice_service
from apps.helpdesk.services.frontoffice_service import HelpDeskError


def _error(exc: HelpDeskError):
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
        raise HelpDeskError("not_found", f"That {label} does not exist.")
    return obj


def _optional(model, pk, label):
    return _lookup(model, pk, label) if pk else None


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


# --------------------------------------------------------------- the lookups


class ReferenceSourceViewSet(AuditedViewSet):
    queryset = ReferenceSource.objects.all()
    serializer_class = ReferenceSourceSerializer
    permission_module = "helpdesk.setup"
    search_fields = ("name",)
    filterset_fields = ("is_active",)


class VisitPurposeViewSet(AuditedViewSet):
    queryset = VisitPurpose.objects.all()
    serializer_class = VisitPurposeSerializer
    permission_module = "helpdesk.setup"
    search_fields = ("name",)
    filterset_fields = ("is_active",)


class ComplaintTypeViewSet(AuditedViewSet):
    queryset = ComplaintType.objects.all()
    serializer_class = ComplaintTypeSerializer
    permission_module = "helpdesk.setup"
    search_fields = ("name",)
    filterset_fields = ("is_active",)

    def destroy(self, request, *args, **kwargs):
        complaint_type = self.get_object()
        if complaint_type.complaints.exists():
            return build_error(
                "type_in_use",
                f"{complaint_type.name} has complaints against it and cannot be "
                "deleted. Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


# ----------------------------------------------------------------- enquiries


class EnquiryViewSet(viewsets.ModelViewSet):
    """
    Admission enquiries.

    ★ An enquiry now has a state, an owner as a key, and a history of notes.
    Legacy had `status varchar(100)` free text, `assigned varchar(100)`, and a
    single description that each edit overwrote.
    """

    queryset = Enquiry.objects.select_related(
        "reference_source", "class_level", "assigned_to"
    ).prefetch_related("notes__noted_by")
    serializer_class = EnquirySerializer
    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.enquiry"
    search_fields = ("reference", "name", "contact", "email", "description")
    filterset_fields = ("status", "source", "class_level", "assigned_to")
    ordering_fields = ("enquired_on", "follow_up_on")
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {
        "add_note": "change",
        "assign": "change",
        "close": "change",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        open_only = self.request.query_params.get("open")
        if open_only == "true":
            queryset = queryset.filter(status__in=("open", "in_progress"))
        elif open_only == "false":
            queryset = queryset.exclude(status__in=("open", "in_progress"))
        return queryset

    @extend_schema(
        parameters=[OpenApiParameter("open", str)],
        request=LogEnquirySerializer,
        responses=EnquirySerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = LogEnquirySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.academics.models import ClassLevel
        from apps.staff.models import StaffProfile

        try:
            enquiry = frontoffice_service.log_enquiry(
                name=data["name"],
                enquired_on=data.get("enquired_on"),
                contact=data.get("contact", ""),
                email=data.get("email", ""),
                address=data.get("address", ""),
                source=data.get("source"),
                reference_source=_optional(
                    ReferenceSource, data.get("reference_source"), "reference"
                ),
                class_level=_optional(
                    ClassLevel, data.get("class_level"), "class level"
                ),
                number_of_children=data.get("number_of_children", 1),
                description=data.get("description", ""),
                assigned_to=_optional(
                    StaffProfile, data.get("assigned_to"), "staff member"
                ),
                follow_up_on=data.get("follow_up_on"),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(
            EnquirySerializer(enquiry).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=AddNoteSerializer, responses=ActivityNoteSerializer)
    @action(detail=True, methods=["post"], url_path="notes")
    def add_note(self, request, pk=None):
        """★ Notes accumulate — legacy overwrote one column."""
        serializer = AddNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.staff.models import StaffProfile

        try:
            note = frontoffice_service.add_note(
                enquiry=self.get_object(),
                note=data["note"],
                noted_on=data.get("noted_on"),
                noted_by=_optional(
                    StaffProfile, data.get("noted_by"), "staff member"
                ),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(
            ActivityNoteSerializer(note).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=AssignSerializer, responses=EnquirySerializer)
    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from apps.staff.models import StaffProfile

        try:
            enquiry = frontoffice_service.assign(
                ticket=self.get_object(),
                staff=_lookup(
                    StaffProfile, serializer.validated_data["staff"], "staff member"
                ),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(EnquirySerializer(enquiry).data)

    @extend_schema(request=CloseEnquirySerializer, responses=EnquirySerializer)
    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        serializer = CloseEnquirySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            enquiry = frontoffice_service.close_enquiry(
                enquiry=self.get_object(),
                outcome=data["outcome"],
                closed_on=data.get("closed_on"),
                admitted_learner=_optional(
                    Learner, data.get("admitted_learner"), "learner"
                ),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(EnquirySerializer(enquiry).data)


# ---------------------------------------------------------------- complaints


class ComplaintViewSet(viewsets.ModelViewSet):
    """
    Complaints.

    ★ Legacy's `complaint` had **no status column at all**, so nothing could say
    whether a complaint had been dealt with — and no due date, so nothing could
    be late.
    """

    queryset = Complaint.objects.select_related(
        "complaint_type", "assigned_to", "learner"
    ).prefetch_related("notes__noted_by")
    serializer_class = ComplaintSerializer
    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.complaint"
    search_fields = ("reference", "name", "contact", "email", "description")
    filterset_fields = ("status", "complaint_type", "source", "assigned_to")
    ordering_fields = ("received_on", "due_on")
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {
        "add_note": "change",
        "assign": "change",
        "resolve": "change",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        open_only = self.request.query_params.get("open")
        if open_only == "true":
            queryset = queryset.filter(status__in=("open", "in_progress"))
        elif open_only == "false":
            queryset = queryset.exclude(status__in=("open", "in_progress"))
        return queryset

    @extend_schema(
        parameters=[OpenApiParameter("open", str)],
        request=LogComplaintSerializer,
        responses=ComplaintSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = LogComplaintSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner
        from apps.staff.models import StaffProfile

        try:
            complaint = frontoffice_service.log_complaint(
                name=data["name"],
                complaint_type=_lookup(
                    ComplaintType, data["complaint_type"], "complaint type"
                ),
                description=data["description"],
                received_on=data.get("received_on"),
                contact=data.get("contact", ""),
                email=data.get("email", ""),
                learner=_optional(Learner, data.get("learner"), "learner"),
                source=data.get("source"),
                assigned_to=_optional(
                    StaffProfile, data.get("assigned_to"), "staff member"
                ),
                due_on=data.get("due_on"),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(
            ComplaintSerializer(complaint).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=AddNoteSerializer, responses=ActivityNoteSerializer)
    @action(detail=True, methods=["post"], url_path="notes")
    def add_note(self, request, pk=None):
        serializer = AddNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.staff.models import StaffProfile

        try:
            note = frontoffice_service.add_note(
                complaint=self.get_object(),
                note=data["note"],
                noted_on=data.get("noted_on"),
                noted_by=_optional(
                    StaffProfile, data.get("noted_by"), "staff member"
                ),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(
            ActivityNoteSerializer(note).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=AssignSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        serializer = AssignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        from apps.staff.models import StaffProfile

        try:
            complaint = frontoffice_service.assign(
                ticket=self.get_object(),
                staff=_lookup(
                    StaffProfile, serializer.validated_data["staff"], "staff member"
                ),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(ComplaintSerializer(complaint).data)

    @extend_schema(request=ResolveComplaintSerializer, responses=ComplaintSerializer)
    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        serializer = ResolveComplaintSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            complaint = frontoffice_service.resolve_complaint(
                complaint=self.get_object(),
                resolution=data["resolution"],
                resolved_on=data.get("resolved_on"),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(ComplaintSerializer(complaint).data)


# ------------------------------------------------------------------ visitors


class VisitorLogViewSet(viewsets.ModelViewSet):
    """
    The visitor book.

    ★ Real timestamps. Legacy stored `in_time` and `out_time` as `varchar(20)`,
    so nothing could compute a stay or say who was still in the building.
    """

    queryset = VisitorLog.objects.select_related("purpose")
    serializer_class = VisitorLogSerializer
    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.visitor"
    search_fields = ("name", "contact", "visiting")
    filterset_fields = ("purpose",)
    ordering_fields = ("signed_in_at",)
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_action_map = {"sign_out": "change"}

    def get_queryset(self):
        queryset = super().get_queryset()
        on_site = self.request.query_params.get("on_site")
        if on_site == "true":
            queryset = queryset.filter(signed_out_at__isnull=True)
        elif on_site == "false":
            queryset = queryset.filter(signed_out_at__isnull=False)
        return queryset

    @extend_schema(
        parameters=[OpenApiParameter("on_site", str)],
        request=SignInSerializer,
        responses=VisitorLogSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = SignInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            visit = frontoffice_service.sign_in(
                name=data["name"],
                purpose=_lookup(VisitPurpose, data["purpose"], "purpose"),
                signed_in_at=data.get("signed_in_at"),
                contact=data.get("contact", ""),
                email=data.get("email", ""),
                visiting=data.get("visiting", ""),
                id_proof=data.get("id_proof", ""),
                number_of_people=data.get("number_of_people", 1),
                note=data.get("note", ""),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(
            VisitorLogSerializer(visit).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=SignOutSerializer, responses=VisitorLogSerializer)
    @action(detail=True, methods=["post"], url_path="sign-out")
    def sign_out(self, request, pk=None):
        serializer = SignOutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            visit = frontoffice_service.sign_out(
                visit=self.get_object(),
                signed_out_at=serializer.validated_data.get("signed_out_at"),
                user=request.user,
            )
        except HelpDeskError as exc:
            return _error(exc)
        return Response(VisitorLogSerializer(visit).data)


# -------------------------------------------------------------- calls, post


class PhoneCallViewSet(AuditedViewSet):
    """
    The call log.

    ★ `duration_minutes` is a real number. Legacy had
    `call_dureation varchar(50)` — misspelled, and untotallable.
    """

    queryset = PhoneCall.objects.select_related("assigned_to")
    serializer_class = PhoneCallSerializer
    permission_module = "helpdesk.call_log"
    search_fields = ("name", "contact", "description")
    filterset_fields = ("direction", "called_on", "assigned_to")
    ordering_fields = ("called_on", "duration_minutes")


class PostalItemViewSet(AuditedViewSet):
    """Post sent and received. Legacy had `date varchar(20)`."""

    queryset = PostalItem.objects.all()
    serializer_class = PostalItemSerializer
    permission_module = "helpdesk.postal"
    search_fields = ("reference_no", "from_title", "to_title", "note")
    filterset_fields = ("direction", "posted_on")
    ordering_fields = ("posted_on",)


# ------------------------------------------------------------------- reports


class OnSiteView(APIView):
    """
    ★ Who is in the building — the question a visitor book exists to answer, and
    the one legacy could not, because its times were `varchar(20)`.
    """

    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.visitor"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("export", str)],
        responses=OnSiteRowSerializer(many=True),
    )
    def get(self, request):
        result = frontoffice_service.on_site()
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "on-site.csv",
                ["Name", "Purpose", "Visiting", "Contact", "People", "Signed in",
                 "Minutes"],
                [
                    [r["name"], r["purpose"], r["visiting"], r["contact"],
                     r["number_of_people"], r["signed_in_at"], r["minutes_so_far"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class OpenTicketsView(APIView):
    """
    Enquiries and complaints still open, in one list.

    Legacy kept them in two tables with no status between them, so a front-desk
    handover meant reading both screens and guessing.
    """

    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("assigned_to", int),
            OpenApiParameter("overdue", str, description="`true` for overdue only."),
            OpenApiParameter("export", str),
        ],
        responses=OpenTicketRowSerializer(many=True),
    )
    def get(self, request):
        from apps.staff.models import StaffProfile

        result = frontoffice_service.open_tickets(
            assigned_to=StaffProfile.objects.filter(
                pk=request.query_params.get("assigned_to")
            ).first(),
            overdue_only=request.query_params.get("overdue") == "true",
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "open-tickets.csv",
                ["Kind", "Reference", "Name", "Subject", "Status", "Assigned to",
                 "Raised", "Due", "Overdue", "Days open"],
                [
                    [r["kind"], r["reference"], r["name"], r["subject"],
                     r["status_display"], r["assigned_to"], r["raised_on"],
                     r["due_on"] or "", "yes" if r["is_overdue"] else "",
                     r["days_open"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class EnquirySummaryView(APIView):
    """
    Where enquiries come from, and how many convert.

    ★ Legacy could not answer this: `source` was free text and nothing linked an
    enquiry to the admission it became.
    """

    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=EnquirySummaryRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = frontoffice_service.enquiry_summary(
            date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "enquiry-summary.csv",
                ["Source", "Total", "Open", "Admitted", "Conversion %"],
                [
                    [r["source_display"], r["total"], r["open"], r["admitted"],
                     r["conversion_pct"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", result["total"], "", result["admitted"],
                    result["conversion_pct"]]],
            )
        return Response(stringify_decimals(result))


class CallSummaryView(APIView):
    """
    How many calls, and how long on the phone.

    ★ Legacy stored `call_dureation` as a `varchar(50)`.
    """

    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=CallSummaryRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = frontoffice_service.call_summary(
            date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "call-summary.csv",
                ["Direction", "Calls", "Total minutes", "Average minutes"],
                [
                    [r["direction_display"], r["calls"], r["total_minutes"],
                     r["average_minutes"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", result["total_calls"], result["total_minutes"], ""]],
            )
        return Response(stringify_decimals(result))


class PostalRegisterView(APIView):
    """Post sent and received."""

    permission_classes = [HasModulePermission]
    permission_module = "helpdesk.postal"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("direction", str),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=PostalRegisterRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = frontoffice_service.postal_register(
            direction=request.query_params.get("direction"),
            date_from=date_from,
            date_to=date_to,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "postal-register.csv",
                ["Reference", "Direction", "From", "To", "Posted", "Note",
                 "Attachment"],
                [
                    [r["reference_no"], r["direction_display"], r["from_title"],
                     r["to_title"], r["posted_on"], r["note"],
                     "yes" if r["has_attachment"] else ""]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))
