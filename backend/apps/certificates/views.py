import csv

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.certificates.models import (
    CertificateTemplate,
    DocumentKind,
    ID_CARD_FIELDS,
    LEARNER_TOKENS,
    STAFF_TOKENS,
    IdCardTemplate,
    IssuedDocument,
)
from apps.certificates.serializers import (
    CertificateTemplateSerializer,
    ExpiringCardRowSerializer,
    IdCardTemplateSerializer,
    IssueBatchSerializer,
    IssueDocumentSerializer,
    IssueRegisterRowSerializer,
    IssuedDocumentSerializer,
    LearnerDocumentRowSerializer,
    PreviewResultSerializer,
    PreviewSerializer,
    RevokeDocumentSerializer,
)
from apps.certificates.services import issuing_service
from apps.certificates.services.issuing_service import CertificateError
from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals


def _error(exc: CertificateError):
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
        raise CertificateError("not_found", f"That {label} does not exist.")
    return obj


def _optional(model, pk, label):
    return _lookup(model, pk, label) if pk else None


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class CertificateTemplateViewSet(AuditedViewSet):
    """
    Certificate designs.

    ★ Behind `certificates.template`. MKS gated designing on
    `design_certificate` — a code whose two checks were **commented out**, so it
    was never created and those paths ran with no gate at all.
    """

    queryset = CertificateTemplate.objects.all()
    serializer_class = CertificateTemplateSerializer
    permission_module = "certificates.template"
    search_fields = ("name", "body")
    filterset_fields = ("audience", "is_active")
    ordering_fields = ("name",)

    @extend_schema(responses={200: dict})
    @action(detail=False, methods=["get"])
    def metadata(self, request):
        return Response({"learner": LEARNER_TOKENS, "staff": STAFF_TOKENS})

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            template = issuing_service.save_certificate_template(
                created_by=request.user, updated_by=request.user, **data
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(
            CertificateTemplateSerializer(template).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            template = issuing_service.save_certificate_template(
                template=instance, updated_by=request.user, **data
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(CertificateTemplateSerializer(template).data)

    def destroy(self, request, *args, **kwargs):
        """A design anything was issued from keeps its history."""
        template = self.get_object()
        if template.issues.exists():
            return build_error(
                "template_has_issues",
                f"{template.name} has documents issued from it and cannot be "
                "deleted. Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class IdCardTemplateViewSet(AuditedViewSet):
    queryset = IdCardTemplate.objects.all()
    serializer_class = IdCardTemplateSerializer
    permission_module = "certificates.id_card_template"
    search_fields = ("name", "title")
    filterset_fields = ("audience", "is_active")
    ordering_fields = ("name",)

    @extend_schema(responses={200: dict})
    @action(detail=False, methods=["get"])
    def metadata(self, request):
        return Response(ID_CARD_FIELDS)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            template = issuing_service.save_id_card_template(
                created_by=request.user, updated_by=request.user, **data
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(
            IdCardTemplateSerializer(template).data, status=status.HTTP_201_CREATED
        )

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, data=request.data, partial=kwargs.pop("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        try:
            template = issuing_service.save_id_card_template(
                template=instance, updated_by=request.user, **data
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(IdCardTemplateSerializer(template).data)

    def destroy(self, request, *args, **kwargs):
        template = self.get_object()
        if template.issues.exists():
            return build_error(
                "template_has_issues",
                f"{template.name} has cards issued from it and cannot be "
                "deleted. Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class IssuedDocumentViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ★ **The record legacy did not have.**

    `certificates` and `id_card` held templates; nothing recorded that a
    document had been produced. Issuing is a `POST` behind `certificates.issue`,
    not a `GET` that renders a view from ids on the URL.
    """

    queryset = IssuedDocument.objects.select_related(
        "learner", "staff", "certificate_template", "id_card_template", "issued_by"
    )
    serializer_class = IssuedDocumentSerializer
    permission_classes = [HasModulePermission]
    permission_module = "certificates.issue"
    search_fields = (
        "serial", "learner__first_name", "learner__last_name",
        "learner__admission_no",
    )
    filterset_fields = ("kind", "learner", "staff", "issued_on")
    ordering_fields = ("issued_on", "serial")
    permission_action_map = {
        "certificate": "add",
        "id_card": "add",
        "batch": "add",
        "preview": "view",
        # Revoking withdraws a document the school has already handed over.
        "revoke": "approve",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        valid = self.request.query_params.get("valid")
        if valid == "false":
            queryset = queryset.filter(revoked_on__isnull=False)
        return queryset

    @extend_schema(request=IssueDocumentSerializer, responses=IssuedDocumentSerializer)
    @action(detail=False, methods=["post"])
    def certificate(self, request):
        """
        ★ Issue a certificate, and record that it was issued.

        MKS's `generate($student, $class, $certificate)` rendered a view from a
        learner id on the URL, with **no permission check**, and wrote nothing
        down.
        """
        serializer = IssueDocumentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner
        from apps.staff.models import StaffProfile

        try:
            document = issuing_service.issue_certificate(
                template=_lookup(
                    CertificateTemplate, data["template"], "certificate design"
                ),
                learner=_optional(Learner, data.get("learner"), "learner"),
                staff=_optional(StaffProfile, data.get("staff"), "staff member"),
                issued_on=data.get("issued_on"),
                note=data.get("note", ""),
                user=request.user,
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(
            IssuedDocumentSerializer(document).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=IssueDocumentSerializer, responses=IssuedDocumentSerializer)
    @action(detail=False, methods=["post"], url_path="id-card")
    def id_card(self, request):
        """Issue an ID card. It expires — legacy had no notion of expiry."""
        serializer = IssueDocumentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner
        from apps.staff.models import StaffProfile

        try:
            document = issuing_service.issue_id_card(
                template=_lookup(IdCardTemplate, data["template"], "ID card design"),
                learner=_optional(Learner, data.get("learner"), "learner"),
                staff=_optional(StaffProfile, data.get("staff"), "staff member"),
                issued_on=data.get("issued_on"),
                note=data.get("note", ""),
                user=request.user,
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(
            IssuedDocumentSerializer(document).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "kind", str, description="`certificate` (default) or `id_card`."
            )
        ],
        request=IssueBatchSerializer,
        responses=None,
    )
    @action(detail=False, methods=["post"])
    def batch(self, request):
        """
        Issue to a list of learners, reporting what it could not do.

        MKS's `generatemultiple()` took a JSON array of ids from POST, produced
        the documents and recorded none of them — with no permission check.
        """
        serializer = IssueBatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        kind = (
            DocumentKind.ID_CARD
            if request.query_params.get("kind") == "id_card"
            else DocumentKind.CERTIFICATE
        )
        model = (
            IdCardTemplate if kind == DocumentKind.ID_CARD else CertificateTemplate
        )

        try:
            result = issuing_service.issue_batch(
                template=_lookup(model, data["template"], "design"),
                learners=list(Learner.objects.filter(pk__in=data["learners"])),
                kind=kind,
                issued_on=data.get("issued_on"),
                user=request.user,
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(stringify_decimals(result), status=status.HTTP_201_CREATED)

    @extend_schema(request=PreviewSerializer, responses=PreviewResultSerializer)
    @action(detail=False, methods=["post"])
    def preview(self, request):
        """See the wording resolved for one recipient, without issuing."""
        serializer = PreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner
        from apps.staff.models import StaffProfile

        try:
            body = issuing_service.render(
                template=_lookup(
                    CertificateTemplate, data["template"], "certificate design"
                ),
                learner=_optional(Learner, data.get("learner"), "learner"),
                staff=_optional(StaffProfile, data.get("staff"), "staff member"),
                serial="(not yet issued)",
            )
        except CertificateError as exc:
            return _error(exc)
        return Response({"body": body})

    @extend_schema(
        request=RevokeDocumentSerializer, responses=IssuedDocumentSerializer
    )
    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        """A document issued in error is revoked, and says why."""
        serializer = RevokeDocumentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            document = issuing_service.revoke(
                document=self.get_object(),
                reason=data["reason"],
                revoked_on=data.get("revoked_on"),
                user=request.user,
            )
        except CertificateError as exc:
            return _error(exc)
        return Response(IssuedDocumentSerializer(document).data)


class IssueRegisterView(APIView):
    """
    ★ What has been issued — the register legacy had no way to produce.
    """

    permission_classes = [HasModulePermission]
    permission_module = "certificates.register"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("kind", str),
            OpenApiParameter("learner", int),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("valid", str, description="`true` for current only."),
            OpenApiParameter("export", str),
        ],
        responses=IssueRegisterRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        from apps.learners.models import Learner

        result = issuing_service.issue_register(
            kind=request.query_params.get("kind"),
            learner=Learner.objects.filter(
                pk=request.query_params.get("learner")
            ).first(),
            date_from=date_from,
            date_to=date_to,
            valid_only=request.query_params.get("valid") == "true",
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "issue-register.csv",
                ["Serial", "Kind", "Recipient", "Admission no", "Design",
                 "Issued", "Issued by", "Valid until", "Valid", "Revoked"],
                [
                    [r["serial"], r["kind_display"], r["recipient"],
                     r["admission_no"], r["template"], r["issued_on"],
                     r["issued_by"], r["valid_until"] or "",
                     "yes" if r["is_valid"] else "no", r["revoked_on"] or ""]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class ExpiringCardsView(APIView):
    """
    ID cards about to lapse. Legacy had no expiry, so this could not be asked.
    """

    permission_classes = [HasModulePermission]
    permission_module = "certificates.register"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("within_days", int),
            OpenApiParameter("export", str),
        ],
        responses=ExpiringCardRowSerializer(many=True),
    )
    def get(self, request):
        raw = request.query_params.get("within_days", "30")
        try:
            within_days = max(int(raw), 0)
        except (TypeError, ValueError):
            return build_error(
                "invalid_within_days",
                "within_days must be a whole number of days.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        result = issuing_service.expiring_cards(within_days=within_days)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "expiring-id-cards.csv",
                ["Serial", "Recipient", "Admission no", "Design", "Valid until",
                 "Days left", "Lapsed"],
                [
                    [r["serial"], r["recipient"], r["admission_no"], r["template"],
                     r["valid_until"], r["days_left"],
                     "yes" if r["has_lapsed"] else ""]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class LearnerDocumentsView(APIView):
    """
    Every document a learner has been given — impossible in legacy, which
    recorded no issue at all.
    """

    permission_classes = [HasModulePermission]
    permission_module = "certificates.register"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("learner", int, required=True)],
        responses=LearnerDocumentRowSerializer(many=True),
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
            stringify_decimals(issuing_service.learner_documents(learner=learner))
        )
