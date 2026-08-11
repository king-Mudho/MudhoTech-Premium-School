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
from apps.finance.models import Account
from apps.partners.models import Partner, PartnerInvoice, PartnerSettlement
from apps.partners.serializers import (
    CreateInvoiceSerializer,
    LinePreviewSerializer,
    OutstandingRowSerializer,
    PartnerInvoiceSerializer,
    PartnerSerializer,
    PartnerSettlementSerializer,
    SettleSerializer,
    StatementRowSerializer,
)
from apps.partners.services import invoicing_service, settlement_service
from apps.partners.services.invoicing_service import PartnerError


def _error(exc: PartnerError):
    """409 — conflicts with the state of the ledger, not malformed input."""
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


class PartnerViewSet(viewsets.ModelViewSet):
    """
    One register for customers and suppliers.

    Legacy kept two tables with identical columns, so a party that both bought
    and sold existed twice and had two half-statements.
    """

    queryset = Partner.objects.select_related("currency")
    serializer_class = PartnerSerializer
    permission_classes = [HasModulePermission]
    permission_module = "partners.customer"
    search_fields = ("code", "name", "email", "phone")
    filterset_fields = ("is_customer", "is_supplier", "is_active")
    ordering_fields = ("name", "code")
    permission_action_map = {"statement": "view"}

    def perform_create(self, serializer):
        from apps.schoolsettings.services import numbering_service

        serializer.save(
            code=numbering_service.allocate("partner_code"),
            created_by=self.request.user,
            updated_by=self.request.user,
        )

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        """A partner with history is deactivated, never deleted."""
        from apps.partners.services import partner_service

        partner = self.get_object()
        if not partner_service.can_delete(partner):
            return build_error(
                "partner_has_history",
                f"{partner.name} has invoices or settlements and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=StatementRowSerializer(many=True),
    )
    @action(detail=True, methods=["get"])
    def statement(self, request, pk=None):
        """One statement covering both directions of trade."""
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = invoicing_service.statement(
            partner=self.get_object(), date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"statement-{result['partner']['code']}.csv",
                ["Date", "Type", "Reference", "Description", "Amount", "Balance"],
                [
                    [r["date"], r["kind"], r["reference"], r["description"],
                     r["amount"], r["balance"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class PartnerInvoiceViewSet(viewsets.ModelViewSet):
    queryset = PartnerInvoice.objects.select_related(
        "partner", "journal_entry", "account"
    ).prefetch_related("lines")
    serializer_class = PartnerInvoiceSerializer
    permission_classes = [HasModulePermission]
    permission_module = "partners.invoice"
    search_fields = ("number", "partner_reference", "partner__name", "description")
    filterset_fields = ("kind", "status", "partner", "invoice_date")
    ordering_fields = ("invoice_date", "number", "total")
    http_method_names = ["get", "post", "delete", "head", "options"]
    permission_action_map = {"issue": "change", "cancel": "approve"}

    def create(self, request, *args, **kwargs):
        serializer = CreateInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        partner = Partner.objects.filter(pk=data["partner"]).first()
        if partner is None:
            return build_error(
                "partner_not_found",
                "That partner does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        account = (
            Account.objects.filter(pk=data["account"]).first()
            if data.get("account")
            else None
        )

        try:
            invoice = invoicing_service.create_invoice(
                partner=partner,
                kind=data["kind"],
                invoice_date=data["invoice_date"],
                due_date=data.get("due_date"),
                partner_reference=data.get("partner_reference", ""),
                description=data.get("description", ""),
                account=account,
                lines=data["lines"],
                issue=data["issue"],
                user=request.user,
            )
        except PartnerError as exc:
            return _error(exc)
        return Response(
            PartnerInvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=None, responses=PartnerInvoiceSerializer)
    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        try:
            invoice = invoicing_service.issue_invoice(
                invoice=self.get_object(), user=request.user
            )
        except PartnerError as exc:
            return _error(exc)
        return Response(PartnerInvoiceSerializer(invoice).data)

    @extend_schema(request=None, responses=PartnerInvoiceSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        try:
            invoice = invoicing_service.cancel_invoice(
                invoice=self.get_object(), user=request.user
            )
        except PartnerError as exc:
            return _error(exc)
        return Response(PartnerInvoiceSerializer(invoice).data)


class PartnerSettlementViewSet(viewsets.ModelViewSet):
    queryset = PartnerSettlement.objects.select_related(
        "partner", "journal_entry"
    ).prefetch_related("allocations__invoice")
    serializer_class = PartnerSettlementSerializer
    permission_classes = [HasModulePermission]
    permission_module = "partners.settlement"
    search_fields = ("number", "reference", "partner__name")
    filterset_fields = ("kind", "partner", "settled_on")
    ordering_fields = ("settled_on", "number")
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {"advice": "view"}

    def create(self, request, *args, **kwargs):
        serializer = SettleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        partner = Partner.objects.filter(pk=data["partner"]).first()
        if partner is None:
            return build_error(
                "partner_not_found",
                "That partner does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        try:
            settlement = settlement_service.settle(
                partner=partner,
                kind=data["kind"],
                amount=data["amount"],
                settled_on=data.get("settled_on"),
                method=data.get("method", "bank_transfer"),
                reference=data.get("reference", ""),
                note=data.get("note", ""),
                allocations=data.get("allocations"),
                user=request.user,
            )
            if data.get("auto_allocate"):
                settlement_service.auto_allocate(
                    settlement=settlement, user=request.user
                )
        except PartnerError as exc:
            return _error(exc)

        settlement.refresh_from_db()
        return Response(
            PartnerSettlementSerializer(settlement).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(responses=None)
    @action(detail=True, methods=["get"])
    def advice(self, request, pk=None):
        """A printable settlement advice."""
        return Response(
            stringify_decimals(settlement_service.receipt(self.get_object()))
        )


class LinePreviewView(APIView):
    """
    The line total, computed server-side.

    The browser never does this arithmetic — legacy did it twice in PHP and got
    it wrong both times, in opposite directions.
    """

    permission_classes = [HasModulePermission]
    permission_module = "partners.invoice"
    permission_action_map = {"post": "view"}

    @extend_schema(request=LinePreviewSerializer, responses=None)
    def post(self, request):
        serializer = LinePreviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            result = invoicing_service.compute_line(**serializer.validated_data)
        except PartnerError as exc:
            return _error(exc)
        return Response(stringify_decimals(result))


class OutstandingView(APIView):
    """Unpaid invoices, aged. Legacy had neither ageing nor a due date."""

    permission_classes = [HasModulePermission]
    permission_module = "partners.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("kind", str, description="sales or purchase"),
            OpenApiParameter("as_of", str),
            OpenApiParameter("export", str),
        ],
        responses=OutstandingRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error
        kind = request.query_params.get("kind")
        if kind and kind not in ("sales", "purchase"):
            return build_error(
                "invalid_kind",
                "kind must be sales or purchase.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        result = invoicing_service.outstanding(kind=kind, as_of=as_of)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "partner-outstanding.csv",
                ["Number", "Type", "Partner", "Invoiced", "Due", "Total", "Paid",
                 "Balance", "Days overdue", "Bucket"],
                [
                    [r["number"], r["kind"], r["partner"], r["invoice_date"],
                     r["due_date"] or "", r["total"], r["paid"], r["balance"],
                     r["days_overdue"], r["bucket"]]
                    for r in result["rows"]
                ]
                + [["", "", "TOTAL", "", "", "", "", result["total"], "", ""]],
            )
        return Response(stringify_decimals(result))
