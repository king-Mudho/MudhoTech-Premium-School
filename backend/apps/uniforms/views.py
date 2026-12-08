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
from apps.uniforms.models import (
    UniformPayment,
    UniformProduct,
    UniformSale,
    UniformVariant,
)
from apps.uniforms.serializers import (
    AddLineSerializer,
    CompleteSaleSerializer,
    CreateVariantSerializer,
    ReceivePaymentSerializer,
    SalesReportRowSerializer,
    UniformStatementRowSerializer,
    StockLevelRowSerializer,
    StartSaleSerializer,
    UniformPaymentSerializer,
    UniformProductSerializer,
    UniformSaleLineSerializer,
    UniformSaleSerializer,
    UniformVariantSerializer,
    VariantPricingSerializer,
    VoidSaleSerializer,
)
from apps.uniforms.services import catalogue_service, pos_service
from apps.uniforms.services.catalogue_service import CatalogueError
from apps.uniforms.services.pos_service import UniformError


def _error(exc):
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


def _id_param(request, name):
    """A numeric id from the query string, or (None, a 400) if it is not one."""
    raw = request.query_params.get(name)
    if raw in (None, ""):
        return None, None
    try:
        return int(raw), None
    except (TypeError, ValueError):
        return None, build_error(
            "invalid_id",
            f"{name} must be a number.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )


def _lookup(model, pk, label):
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise UniformError("not_found", f"That {label} does not exist.")
    return obj


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class UniformProductViewSet(AuditedViewSet):
    queryset = UniformProduct.objects.all()
    serializer_class = UniformProductSerializer
    permission_module = "uniforms.item"
    search_fields = ("code", "name")
    filterset_fields = ("is_active",)
    ordering_fields = ("code", "name")

    def destroy(self, request, *args, **kwargs):
        """A product with variants is deactivated, never deleted."""
        product = self.get_object()
        if product.variants.exists():
            return build_error(
                "product_has_variants",
                f"{product.name} has variants and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class UniformVariantViewSet(viewsets.ModelViewSet):
    """
    Variants are created through the service, because creating one also creates
    the `inventory.Item` that holds its stock.
    """

    queryset = UniformVariant.objects.select_related("product", "item")
    serializer_class = UniformVariantSerializer
    permission_classes = [HasModulePermission]
    permission_module = "uniforms.item"
    search_fields = ("product__code", "product__name", "item__code", "size", "colour")
    filterset_fields = ("product", "gender", "is_active")
    ordering_fields = ("size", "selling_price")
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    permission_action_map = {"pricing": "change"}

    @extend_schema(request=CreateVariantSerializer, responses=UniformVariantSerializer)
    def create(self, request, *args, **kwargs):
        serializer = CreateVariantSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            variant = catalogue_service.create_variant(
                product=_lookup(UniformProduct, data["product"], "product"),
                size=data.get("size", ""),
                colour=data.get("colour", ""),
                style=data.get("style", ""),
                gender=data.get("gender", "any"),
                selling_price=data["selling_price"],
                unit_cost=data.get("unit_cost", 0),
                reorder_level=data.get("reorder_level", 0),
                user=request.user,
            )
        except (CatalogueError, UniformError) as exc:
            return _error(exc)
        return Response(
            UniformVariantSerializer(variant).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=VariantPricingSerializer, responses=UniformVariantSerializer)
    @action(detail=True, methods=["post"])
    def pricing(self, request, pk=None):
        """
        Set the price, the cost, or both. Past sales keep what they were charged.
        """
        serializer = VariantPricingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        variant = self.get_object()
        try:
            if "selling_price" in data:
                variant = catalogue_service.set_price(
                    variant=variant,
                    selling_price=data["selling_price"],
                    user=request.user,
                )
            if "unit_cost" in data:
                variant = catalogue_service.set_cost(
                    variant=variant, unit_cost=data["unit_cost"], user=request.user
                )
        except CatalogueError as exc:
            return _error(exc)
        return Response(UniformVariantSerializer(variant).data)

    def destroy(self, request, *args, **kwargs):
        """
        Deactivate rather than delete: legacy removed the `uniformitem` row and
        left every past sale referring to nothing.
        """
        try:
            variant = catalogue_service.deactivate_variant(
                variant=self.get_object(), user=request.user
            )
        except CatalogueError as exc:
            return _error(exc)
        return Response(UniformVariantSerializer(variant).data)


class UniformSaleViewSet(viewsets.ModelViewSet):
    """
    The counter.

    ★ A sale is not an ordinary create-and-edit resource: it is opened, filled,
    completed and — if wrong — voided. Legacy did the whole thing inside
    `Uniformpos::index()`, a `GET` handler gated on `can_view`.
    """

    queryset = UniformSale.objects.select_related("learner", "store", "sold_by")
    serializer_class = UniformSaleSerializer
    permission_classes = [HasModulePermission]
    permission_module = "uniforms.pos"
    search_fields = ("number", "customer_name", "learner__first_name", "learner__last_name")
    filterset_fields = ("status", "store", "learner", "sold_on")
    ordering_fields = ("sold_on", "number", "total")
    http_method_names = ["get", "post", "delete", "head", "options"]
    permission_action_map = {
        "add_line": "change",
        "remove_line": "change",
        "complete": "change",
        # Voiding puts stock back and reverses a ledger posting.
        "void": "approve",
    }

    @extend_schema(request=StartSaleSerializer, responses=UniformSaleSerializer)
    def create(self, request, *args, **kwargs):
        serializer = StartSaleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.inventory.models import Store
        from apps.learners.models import Learner

        try:
            sale = pos_service.start_sale(
                store=_lookup(Store, data["store"], "store"),
                learner=(
                    _lookup(Learner, data["learner"], "learner")
                    if data.get("learner")
                    else None
                ),
                customer_name=data.get("customer_name", ""),
                sold_on=data.get("sold_on"),
                user=request.user,
            )
        except UniformError as exc:
            return _error(exc)
        return Response(UniformSaleSerializer(sale).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=AddLineSerializer, responses=UniformSaleSerializer)
    @action(detail=True, methods=["post"], url_path="lines")
    def add_line(self, request, pk=None):
        serializer = AddLineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            pos_service.add_line(
                sale=self.get_object(),
                variant=_lookup(UniformVariant, data["variant"], "variant"),
                quantity=data["quantity"],
                discount_amount=data.get("discount_amount", 0),
                user=request.user,
            )
        except UniformError as exc:
            return _error(exc)
        return Response(
            UniformSaleSerializer(self.get_object()).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(responses=UniformSaleSerializer)
    @action(detail=True, methods=["delete"], url_path=r"lines/(?P<line_id>\d+)")
    def remove_line(self, request, pk=None, line_id=None):
        try:
            pos_service.remove_line(sale=self.get_object(), line_id=int(line_id))
        except UniformError as exc:
            return _error(exc)
        return Response(UniformSaleSerializer(self.get_object()).data)

    @extend_schema(request=CompleteSaleSerializer, responses=UniformSaleSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """
        ★ Take the money, move the stock, post the ledger — one transaction.
        The change returned is `tendered − total`, not the unit price.
        """
        serializer = CompleteSaleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            sale = pos_service.complete_sale(
                sale=self.get_object(),
                amount_tendered=data.get("amount_tendered", 0),
                payment_method=data.get("payment_method", "cash"),
                on_account=data.get("on_account", False),
                user=request.user,
            )
        except UniformError as exc:
            return _error(exc)
        return Response(UniformSaleSerializer(sale).data)

    @extend_schema(request=VoidSaleSerializer, responses=UniformSaleSerializer)
    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        serializer = VoidSaleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            sale = pos_service.void_sale(
                sale=self.get_object(),
                reason=serializer.validated_data.get("reason", ""),
                user=request.user,
            )
        except UniformError as exc:
            return _error(exc)
        return Response(UniformSaleSerializer(sale).data)

    def destroy(self, request, *args, **kwargs):
        """Only a draft can be discarded. A completed sale is voided."""
        sale = self.get_object()
        if sale.status != "draft":
            return build_error(
                "sale_not_draft",
                f"{sale.number} is completed. Void it rather than deleting it.",
                status_code=status.HTTP_409_CONFLICT,
            )
        sale.delete(deleted_by=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class UniformSaleLineListView(APIView):
    """The lines of one sale, for the receipt."""

    permission_classes = [HasModulePermission]
    permission_module = "uniforms.pos"
    permission_action_map = {"get": "view"}

    @extend_schema(responses=UniformSaleLineSerializer(many=True))
    def get(self, request, pk):
        sale = UniformSale.objects.filter(pk=pk).first()
        if sale is None:
            return build_error(
                "not_found", "That sale does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return Response(UniformSaleLineSerializer(sale.lines.all(), many=True).data)


class UniformPaymentViewSet(viewsets.ModelViewSet):
    queryset = UniformPayment.objects.select_related("learner").prefetch_related(
        "allocations__sale"
    )
    serializer_class = UniformPaymentSerializer
    permission_classes = [HasModulePermission]
    permission_module = "uniforms.receipting"
    search_fields = ("number", "reference", "learner__first_name", "learner__last_name")
    filterset_fields = ("learner", "method", "received_on")
    ordering_fields = ("received_on", "number", "amount")
    http_method_names = ["get", "post", "head", "options"]

    @extend_schema(request=ReceivePaymentSerializer, responses=UniformPaymentSerializer)
    def create(self, request, *args, **kwargs):
        serializer = ReceivePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            payment = pos_service.receive_payment(
                learner=_lookup(Learner, data["learner"], "learner"),
                amount=data["amount"],
                received_on=data.get("received_on"),
                method=data.get("method", "cash"),
                reference=data.get("reference", ""),
                note=data.get("note", ""),
                allocations=data.get("allocations"),
                user=request.user,
            )
        except UniformError as exc:
            return _error(exc)
        return Response(
            UniformPaymentSerializer(payment).data, status=status.HTTP_201_CREATED
        )


class UniformStockLevelView(APIView):
    """
    What the shop holds — legacy's `Unifstocklevel`, but reading the real ledger
    instead of a `varchar(200)` on the catalogue row.
    """

    permission_classes = [HasModulePermission]
    permission_module = "uniforms.stock"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("store", int),
            OpenApiParameter("product", int),
            OpenApiParameter("low", str, description="Pass `true` for reorder only."),
            OpenApiParameter("as_of", str),
            OpenApiParameter("export", str),
        ],
        responses=StockLevelRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        from apps.inventory.models import Store

        store_id, error = _id_param(request, "store")
        if error:
            return error
        product_id, error = _id_param(request, "product")
        if error:
            return error
        result = catalogue_service.stock_levels(
            store=Store.objects.filter(pk=store_id).first() if store_id else None,
            product=(
                UniformProduct.objects.filter(pk=product_id).first()
                if product_id
                else None
            ),
            low_only=request.query_params.get("low") == "true",
            as_of=as_of,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "uniform-stock.csv",
                ["Code", "Product", "Size", "Colour", "Style", "Gender", "On hand",
                 "Reorder level", "Unit cost", "Price", "At cost", "At retail"],
                [
                    [r["code"], r["product"], r["size"], r["colour"], r["style"],
                     r["gender"], r["on_hand"], r["reorder_level"], r["unit_cost"],
                     r["selling_price"], r["value_at_cost"], r["value_at_retail"]]
                    for r in result["rows"]
                ]
                + [["", "TOTAL", "", "", "", "", "", "", "", "",
                    result["total_at_cost"], result["total_at_retail"]]],
            )
        return Response(stringify_decimals(result))


class UniformStatementView(APIView):
    """
    A learner's uniform account.

    Legacy's `uniformstatement` held `debit`, `credit` and `balance` as
    `decimal(10,0)` — a statement that could not express cents.
    """

    permission_classes = [HasModulePermission]
    permission_module = "uniforms.statement"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("learner", int, required=True),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=UniformStatementRowSerializer(many=True),
    )
    def get(self, request):
        from apps.learners.models import Learner

        learner_id, error = _id_param(request, "learner")
        if error:
            return error
        learner = Learner.objects.filter(pk=learner_id).first() if learner_id else None
        if learner is None:
            return build_error(
                "learner_required", "Pass ?learner=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        result = pos_service.statement(
            learner=learner, date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"uniform-statement-{learner.admission_no}.csv",
                ["Date", "Type", "Reference", "Description", "Amount", "Balance"],
                [["", "", "", "OPENING BALANCE", "", result["opening_balance"]]]
                + [
                    [r["date"], r["kind"], r["reference"], r["description"],
                     r["amount"], r["balance"]]
                    for r in result["rows"]
                ]
                + [["", "", "", "CLOSING BALANCE", "", result["closing_balance"]]],
            )
        return Response(stringify_decimals(result))


class UniformSalesReportView(APIView):
    """
    ★ What the shop sold and what it made on it — a report legacy could not
    produce, because no sale line ever carried a cost.
    """

    permission_classes = [HasModulePermission]
    permission_module = "uniforms.statement"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("store", int),
            OpenApiParameter("export", str),
        ],
        responses=SalesReportRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        from apps.inventory.models import Store

        store_id, error = _id_param(request, "store")
        if error:
            return error
        result = pos_service.sales_report(
            date_from=date_from,
            date_to=date_to,
            store=Store.objects.filter(pk=store_id).first() if store_id else None,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "uniform-sales.csv",
                ["Number", "Date", "Customer", "Units", "Total", "Cost", "Margin",
                 "Paid", "Balance"],
                [
                    [r["number"], r["date"], r["customer"], r["units"], r["total"],
                     r["cost"], r["margin"], r["paid"], r["balance"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", "", "", "", result["total_revenue"],
                    result["total_cost"], result["total_margin"], "", ""]],
            )
        return Response(stringify_decimals(result))
