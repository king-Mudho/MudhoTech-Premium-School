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
    CertificateLayout,
    Signatory,
    CertificateTemplate,
    DocumentKind,
    ID_CARD_FIELDS,
    LEARNER_TOKENS,
    STAFF_TOKENS,
    IdCardTemplate,
    IssuedDocument,
)
from apps.certificates.serializers import (
    TemplateEventSerializer,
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
    CardPreviewResultSerializer,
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


def _issued(document):
    """The new document, plus anything the issuer should check (not stored)."""
    data = {**IssuedDocumentSerializer(document).data, "notes": getattr(document, "issue_notes", [])}
    return Response(data, status=status.HTTP_201_CREATED)


def _optional(model, pk, label):
    return _lookup(model, pk, label) if pk else None


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class TemplateReviewMixin:
    """
    The review workflow for a design (BR-CRT-020..023). Submitting, withdrawing,
    retiring and reinstating need `change`; approving and returning need
    `approve`. Each step takes an optional `note` (required to return).
    """

    permission_action_map = {
        "submit": "change", "withdraw": "change", "retire": "change", "reinstate": "change",
        "approve": "approve", "return_for_changes": "approve", "history": "view",
    }

    def _step(self, request, step, **kwargs):
        from apps.certificates.services import template_lifecycle

        template = self.get_object()
        note = str(request.data.get("note", "") or "")[:500]
        try:
            template = getattr(template_lifecycle, step)(template, user=request.user, note=note, **kwargs)
        except CertificateError as exc:
            return _error(exc)
        return Response(self.get_serializer(template).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._step(request, "submit")

    @action(detail=True, methods=["post"])
    def withdraw(self, request, pk=None):
        return self._step(request, "withdraw")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._step(request, "approve")

    @action(detail=True, methods=["post"], url_path="return")
    def return_for_changes(self, request, pk=None):
        return self._step(request, "return_for_changes")

    @action(detail=True, methods=["post"])
    def retire(self, request, pk=None):
        return self._step(request, "retire")

    @action(detail=True, methods=["post"])
    def reinstate(self, request, pk=None):
        return self._step(request, "reinstate")

    @extend_schema(responses=TemplateEventSerializer(many=True))
    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        from apps.certificates.services import template_lifecycle

        return Response(TemplateEventSerializer(template_lifecycle.history(self.get_object()), many=True).data)


class CertificateTemplateViewSet(TemplateReviewMixin, AuditedViewSet):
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
    filterset_fields = ("audience", "is_active", "status")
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
                "deleted. Retire it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class IdCardTemplateViewSet(TemplateReviewMixin, AuditedViewSet):
    queryset = IdCardTemplate.objects.all()
    serializer_class = IdCardTemplateSerializer
    permission_module = "certificates.id_card_template"
    search_fields = ("name", "title")
    filterset_fields = ("audience", "is_active", "status")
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
                "deleted. Retire it instead.",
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
        "preview_card": "view",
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
        return _issued(document)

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
        return _issued(document)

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
            if template.design or template.layout_version_id:
                person = learner or staff
                rendered = issuing_service.render_certificate_artwork(
                    template=template,
                    recipient_name=person.full_name if person else issuing_service.SAMPLE_RECIPIENT,
                    wording=body, issued_on=None, sample=True,
                )
                result.update(svg=rendered.svg, warnings=list(rendered.warnings),
                              notes=issuing_service.notes_for(rendered))
        except CertificateError as exc:
            return _error(exc)
        return Response(result)

    @extend_schema(request=PreviewSerializer, responses=CardPreviewResultSerializer)
    @action(detail=False, methods=["post"], url_path="preview-card")
    def preview_card(self, request):
        """A SAMPLE of an ID card for one cardholder, without issuing (BR-CRT-026)."""
        serializer = PreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner
        from apps.staff.models import StaffProfile

        try:
            result = issuing_service.preview_id_card(
                template=_lookup(IdCardTemplate, data["template"], "ID card design"),
                learner=_optional(Learner, data.get("learner"), "learner"),
                staff=_optional(StaffProfile, data.get("staff"), "staff member"),
            )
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
        record = document.rendered_design or {}
        return Response({
            "front": document.rendered_svg,
            "back": document.rendered_svg_back,
            "width_mm": record.get("width_mm") or (design.width_mm if design else 0),
            "height_mm": record.get("height_mm") or (design.height_mm if design else 0),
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


class CertificateLayoutViewSet(viewsets.ModelViewSet):
    """
    Template-editor layouts (BR-CRT-013..016). Behind `certificates.template`,
    the same right as designing templates: `add` creates and copies layouts,
    `change` saves new versions, restores and archives, `delete` deletes an
    unused layout. Previewing unsaved work needs only `view`.
    """

    queryset = CertificateLayout.objects.all()
    permission_classes = [HasModulePermission]
    permission_module = "certificates.template"
    permission_action_map = {
        "preview": "view", "editor_options": "view", "versions": "view", "version": "view",
        "save": "change", "restore": "change", "archive": "change", "unarchive": "change",
        "duplicate": "add",
    }
    search_fields = ("name", "description")
    filterset_fields = ("is_archived", "kind")
    ordering_fields = ("name", "updated_at")
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_serializer_class(self):
        from apps.certificates.serializers import CertificateLayoutSerializer

        return CertificateLayoutSerializer

    def create(self, request, *args, **kwargs):
        from apps.certificates.serializers import CertificateLayoutSerializer, CreateLayoutSerializer
        from apps.certificates.services import layout_service

        serializer = CreateLayoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            layout = layout_service.create_layout(user=request.user, **serializer.validated_data)
        except CertificateError as exc:
            return _error(exc)
        return Response(CertificateLayoutSerializer(layout).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        # Only the name and description change here; the drawing changes only
        # through `save`, which writes a new version.
        serializer.save(updated_by=self.request.user)

    def update(self, request, *args, **kwargs):
        name = request.data.get("name")
        layout = self.get_object()
        if name and type(layout).objects.filter(name__iexact=name.strip()).exclude(pk=layout.pk).exists():
            return build_error("name_taken", "A layout with that name already exists.",
                               status_code=status.HTTP_409_CONFLICT)
        kwargs["partial"] = True
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        from apps.certificates.services import layout_service

        try:
            layout_service.delete_layout(layout=self.get_object())
        except CertificateError as exc:
            return _error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["get"], url_path="editor-options")
    def editor_options(self, request):
        """What the editor may offer: pages, fields, starting points, limits."""
        from apps.certificates.designs import CERTIFICATE_DESIGNS, ID_CARD_DESIGNS
        from apps.certificates.layouts import CARD_FIELDS, FIELDS, MAX_ELEMENTS, MIN_QR_MM, PAGES, SAFE_MARGIN_MM
        from apps.schoolsettings.models import School

        return Response({
            "pages": [{"key": p.key, "label": p.label, "width_mm": p.width_mm, "height_mm": p.height_mm,
                       "kind": p.kind, "safe_margin_mm": p.safe_margin_mm, "min_qr_mm": p.min_qr_mm}
                      for p in PAGES.values()],
            "fields": FIELDS,
            # BR-CRT-024: the only values a card layout can print.
            "card_fields": CARD_FIELDS,
            "designs": [{"key": d.key, "title": d.title, "primary": d.primary, "accent": d.accent}
                        for d in CERTIFICATE_DESIGNS.values()],
            "card_designs": [{"key": d.key, "title": d.title, "primary": d.primary.lower(),
                              "accent": d.accent.lower(), "audience": d.audience}
                             for d in ID_CARD_DESIGNS.values()],
            "safe_margin_mm": SAFE_MARGIN_MM,
            "min_qr_mm": MIN_QR_MM,
            "max_elements": MAX_ELEMENTS,
            "has_logo": bool(School.load().logo),
            # Names only; the images are drawn server-side.
            "signatories": [{"id": s.pk, "name": s.name, "title": s.title}
                            for s in Signatory.objects.filter(is_active=True)],
        })

    @action(detail=False, methods=["post"])
    def preview(self, request):
        """Draw unsaved editor work with sample values (marked SAMPLE)."""
        from apps.certificates.serializers import LayoutPreviewSerializer
        from apps.certificates.services import layout_service

        serializer = LayoutPreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        options = {k: data.pop(k) for k in ("stress", "title", "wording")}
        data.setdefault("back_elements", [])
        try:
            result = layout_service.preview(data, **options)
        except CertificateError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_400_BAD_REQUEST,
                               details={"element": getattr(exc, "element", None)})
        return Response({"svg": result.svg, "back_svg": result.back_svg, "findings": result.findings,
                         "fitted": result.fitted, "width_mm": result.width_mm, "height_mm": result.height_mm})

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        from apps.certificates.serializers import LayoutVersionSummarySerializer

        layout = self.get_object()
        return Response(LayoutVersionSummarySerializer(layout.versions.order_by("-number"), many=True).data)

    @action(detail=True, methods=["get"], url_path=r"versions/(?P<number>\d+)")
    def version(self, request, pk=None, number=None):
        from apps.certificates.serializers import LayoutVersionSerializer

        version = self.get_object().versions.filter(number=number).first()
        if version is None:
            return build_error("not_found", "That version does not exist.",
                               status_code=status.HTTP_404_NOT_FOUND)
        return Response(LayoutVersionSerializer(version).data)

    @action(detail=True, methods=["post"])
    def save(self, request, pk=None):
        from apps.certificates.serializers import LayoutVersionSerializer, SaveLayoutVersionSerializer
        from apps.certificates.services import layout_service

        serializer = SaveLayoutVersionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        note = data.pop("note")
        try:
            version, created = layout_service.save_version(layout=self.get_object(), data=data, note=note,
                                                           user=request.user)
        except CertificateError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_400_BAD_REQUEST
                               if exc.code not in ("layout_archived",) else status.HTTP_409_CONFLICT,
                               details={"element": getattr(exc, "element", None)})
        return Response({"created": created, "version": LayoutVersionSerializer(version).data},
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        from apps.certificates.serializers import LayoutVersionSerializer, RestoreLayoutVersionSerializer
        from apps.certificates.services import layout_service

        serializer = RestoreLayoutVersionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            version = layout_service.restore_version(layout=self.get_object(),
                                                     number=serializer.validated_data["number"],
                                                     user=request.user)
        except CertificateError as exc:
            return _error(exc)
        return Response(LayoutVersionSerializer(version).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        from apps.certificates.serializers import CertificateLayoutSerializer, DuplicateLayoutSerializer
        from apps.certificates.services import layout_service

        serializer = DuplicateLayoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            copy = layout_service.duplicate_layout(layout=self.get_object(),
                                                   name=serializer.validated_data["name"], user=request.user)
        except CertificateError as exc:
            return _error(exc)
        return Response(CertificateLayoutSerializer(copy).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        from apps.certificates.serializers import CertificateLayoutSerializer
        from apps.certificates.services import layout_service

        layout = layout_service.set_archived(layout=self.get_object(), archived=True, user=request.user)
        return Response(CertificateLayoutSerializer(layout).data)

    @action(detail=True, methods=["post"])
    def unarchive(self, request, pk=None):
        from apps.certificates.serializers import CertificateLayoutSerializer
        from apps.certificates.services import layout_service

        layout = layout_service.set_archived(layout=self.get_object(), archived=False, user=request.user)
        return Response(CertificateLayoutSerializer(layout).data)


class SignatoryViewSet(viewsets.ViewSet):
    """
    Who may sign certificates (BR-CRT-017..019). Behind `certificates.signatory`.
    Create and replace take multipart with a `signature` image file.
    """

    permission_classes = [HasModulePermission]
    permission_module = "certificates.signatory"

    def _get(self, pk):
        from apps.certificates.models import Signatory

        obj = Signatory.objects.filter(pk=pk).first()
        if obj is None:
            raise CertificateError("not_found", "That signatory does not exist.")
        return obj

    def list(self, request):
        from apps.certificates.models import Signatory
        from apps.certificates.serializers import SignatorySerializer

        qs = Signatory.objects.all()
        if request.query_params.get("is_active") in ("true", "false"):
            qs = qs.filter(is_active=request.query_params["is_active"] == "true")
        return Response(SignatorySerializer(qs, many=True).data)

    def retrieve(self, request, pk=None):
        from apps.certificates.serializers import SignatorySerializer

        try:
            return Response(SignatorySerializer(self._get(pk)).data)
        except CertificateError as exc:
            return build_error(exc.code, exc.message, status_code=status.HTTP_404_NOT_FOUND)

    def create(self, request):
        from apps.certificates.serializers import SignatorySerializer, SignatoryWriteSerializer
        from apps.certificates.services import signatory_service

        serializer = SignatoryWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            obj = signatory_service.create(name=data.get("name"), title=data.get("title"),
                                           signature=data.get("signature"), user=request.user)
        except CertificateError as exc:
            return build_error(exc.code, exc.message)
        return Response(SignatorySerializer(obj).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        from apps.certificates.serializers import SignatorySerializer, SignatoryWriteSerializer
        from apps.certificates.services import signatory_service

        serializer = SignatoryWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            obj = signatory_service.update(signatory=self._get(pk), user=request.user,
                                           **serializer.validated_data)
        except CertificateError as exc:
            code = status.HTTP_404_NOT_FOUND if exc.code == "not_found" else status.HTTP_400_BAD_REQUEST
            return build_error(exc.code, exc.message, status_code=code)
        return Response(SignatorySerializer(obj).data)

    def destroy(self, request, pk=None):
        from apps.certificates.services import signatory_service

        try:
            signatory_service.delete(signatory=self._get(pk))
        except CertificateError as exc:
            code = status.HTTP_404_NOT_FOUND if exc.code == "not_found" else status.HTTP_409_CONFLICT
            return build_error(exc.code, exc.message, status_code=code)
        return Response(status=status.HTTP_204_NO_CONTENT)
