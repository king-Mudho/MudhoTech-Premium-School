import csv

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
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
    ArtworkSerializer,
    CertificateTemplateSerializer,
    VerificationResultSerializer,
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
        "artwork": "view",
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
                request_key=data.get("request_key"),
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
                request_key=data.get("request_key"),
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
            template = _lookup(CertificateTemplate, data["template"], "certificate design")
            learner = _optional(Learner, data.get("learner"), "learner")
            staff = _optional(StaffProfile, data.get("staff"), "staff member")
            body = issuing_service.render(
                template=template, learner=learner, staff=staff,
                serial="(not yet issued)",
            )
            result = {"body": body}
            if template.design:
                person = learner or staff
                rendered = issuing_service.render_certificate_artwork(
                    template=template,
                    recipient_name=person.full_name if person else issuing_service.SAMPLE_RECIPIENT,
                    wording=body, issued_on=None, sample=True,
                )
                result.update(svg=rendered.svg, warnings=list(rendered.warnings))
        except CertificateError as exc:
            return _error(exc)
        return Response(result)

    @extend_schema(responses=ArtworkSerializer)
    @action(detail=True, methods=["get"])
    def artwork(self, request, pk=None):
        """
        The finished print artwork frozen at issue (BR-CRT-007). Shown in an
        `<img>`, never inlined, so even a tampered SVG cannot run anything.
        """
        document = self.get_object()
        if not document.rendered_svg:
            return build_error(
                "no_artwork",
                "This document was issued from a plain template and has no print artwork.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        template = document.certificate_template or document.id_card_template
        from apps.certificates.designs import CERTIFICATE_DESIGNS, ID_CARD_DESIGNS

        design = (CERTIFICATE_DESIGNS if document.certificate_template_id else ID_CARD_DESIGNS).get(
            (document.rendered_design or {}).get("design") or (template.design if template else "")
        )
        return Response({
            "front": document.rendered_svg,
            "back": document.rendered_svg_back,
            "width_mm": design.width_mm if design else 0,
            "height_mm": design.height_mm if design else 0,
            "sha256": document.artwork_sha256,
        })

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


class DesignCatalogueView(APIView):
    """
    The print designs from the design pack, with a sample of each, so a
    template designer picks a design by seeing it. Samples say SAMPLE and
    use no real person's details.
    """

    permission_classes = [HasModulePermission]
    permission_module = "certificates.template"

    @extend_schema(responses={200: dict})
    def get(self, request):
        from apps.certificates.designs import CERTIFICATE_DESIGNS, ID_CARD_DESIGNS

        kind = request.query_params.get("kind", "certificate")
        if kind == "id_card":
            rows = []
            for key, d in ID_CARD_DESIGNS.items():
                front, back = issuing_service.sample_id_card(key)
                rows.append({"key": key, "title": d.title, "audience": d.audience,
                             "primary": d.primary, "accent": d.accent,
                             "width_mm": d.width_mm, "height_mm": d.height_mm,
                             "front": front, "back": back})
            return Response(rows)
        rows = []
        for key, d in CERTIFICATE_DESIGNS.items():
            rows.append({"key": key, "title": d.title, "style": d.style,
                         "primary": d.primary, "accent": d.accent,
                         "default_wording": d.default_wording,
                         "width_mm": d.width_mm, "height_mm": d.height_mm,
                         "front": issuing_service.sample_certificate(key).svg})
        return Response(rows)


class VerifyDocumentView(APIView):
    """
    BR-CRT-008. The public check behind a document's QR code.

    Anyone may ask, so it says only whether the document is genuine and
    current: no names, photos, birth dates or contact details. Rate limited,
    and tokens carry 96 bits of randomness, so they cannot be guessed.
    """

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "document_verify"

    @extend_schema(responses={200: VerificationResultSerializer})
    def get(self, request, token):
        result = issuing_service.public_verification(token)
        if result is None:
            return build_error(
                "not_found",
                "No document matches this code. Check it was typed exactly as printed.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        response = Response(result)
        response["Cache-Control"] = "no-store"
        return response
