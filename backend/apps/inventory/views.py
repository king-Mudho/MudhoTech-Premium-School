import csv

from django.db.models import F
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
from apps.inventory.models import (
    Item,
    ItemCategory,
    ItemIssue,
    StockMovement,
    Store,
)
from apps.inventory.serializers import (
    AdjustStockSerializer,
    IssueItemSerializer,
    ItemCategorySerializer,
    ItemIssueSerializer,
    ItemSerializer,
    StockLedgerRowSerializer,
    OutstandingIssueRowSerializer,
    ReceiveStockSerializer,
    ReturnItemSerializer,
    StockMovementSerializer,
    StockRowSerializer,
    StoreSerializer,
    TransferStockSerializer,
)
from apps.inventory.services import stock_service
from apps.inventory.services.stock_service import InventoryError


def _error(exc: InventoryError):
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


class InUseOnDelete:
    """
    BR-INV-010. A store or category with stock history is refused with a
    reason. Every reference to them is PROTECT, which surfaced as a server error.
    """

    in_use_code = "in_use"

    def destroy(self, request, *args, **kwargs):
        from django.db.models import ProtectedError

        instance = self.get_object()
        try:
            instance.delete()
        except ProtectedError as exc:
            kinds = sorted(
                {str(obj._meta.verbose_name_plural) for obj in exc.protected_objects}
            )
            return build_error(
                self.in_use_code,
                f"{instance} is in use ({', '.join(kinds)}) and cannot be deleted. "
                "Mark it inactive instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


def _lookup(model, pk, label):
    obj = model.objects.filter(pk=pk).first()
    if obj is None:
        raise InventoryError("not_found", f"That {label} does not exist.")
    return obj


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class ItemCategoryViewSet(InUseOnDelete, AuditedViewSet):
    queryset = ItemCategory.objects.all()
    serializer_class = ItemCategorySerializer
    permission_module = "inventory.item"
    search_fields = ("name",)
    filterset_fields = ("is_active",)
    in_use_code = "category_in_use"


class StoreViewSet(InUseOnDelete, AuditedViewSet):
    queryset = Store.objects.all()
    serializer_class = StoreSerializer
    permission_module = "inventory.store"
    search_fields = ("code", "name")
    filterset_fields = ("is_active",)
    in_use_code = "store_in_use"


class ItemViewSet(AuditedViewSet):
    queryset = Item.objects.select_related("category")
    serializer_class = ItemSerializer
    permission_module = "inventory.item"
    search_fields = ("code", "name")
    filterset_fields = ("category", "is_active")
    ordering_fields = ("code", "name")

    def destroy(self, request, *args, **kwargs):
        """An item with movement history is deactivated, never deleted."""
        item = self.get_object()
        if item.movements.exists():
            return build_error(
                "item_has_movements",
                f"{item.name} has stock history and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class StockMovementViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Movements are read-only here: each is created by the action that caused it,
    so a receipt, an issue and an adjustment cannot be confused for one another.
    """

    queryset = StockMovement.objects.select_related("item", "store", "supplier")
    serializer_class = StockMovementSerializer
    permission_classes = [HasModulePermission]
    permission_module = "inventory.stock"
    search_fields = ("item__code", "item__name", "reference")
    filterset_fields = ("item", "store", "kind", "moved_on")
    ordering_fields = ("moved_on",)
    permission_action_map = {
        "receive": "add",
        "adjust": "approve",
        "transfer": "change",
    }

    @extend_schema(request=ReceiveStockSerializer, responses=StockMovementSerializer)
    @action(detail=False, methods=["post"])
    def receive(self, request):
        serializer = ReceiveStockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            from apps.partners.models import Partner

            movement = stock_service.receive_stock(
                item=_lookup(Item, data["item"], "item"),
                store=_lookup(Store, data["store"], "store"),
                quantity=data["quantity"],
                supplier=(
                    _lookup(Partner, data["supplier"], "supplier")
                    if data.get("supplier")
                    else None
                ),
                unit_cost=data.get("unit_cost"),
                moved_on=data.get("moved_on"),
                reference=data.get("reference", ""),
                note=data.get("note", ""),
                user=request.user,
            )
        except InventoryError as exc:
            return _error(exc)
        return Response(
            StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=AdjustStockSerializer, responses=StockMovementSerializer)
    @action(detail=False, methods=["post"])
    def adjust(self, request):
        """
        Correct the book figure after a count. An `approve` action — legacy let
        anyone flip a `+` to a `-` with no permission check at all.
        """
        serializer = AdjustStockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            movement = stock_service.adjust_stock(
                item=_lookup(Item, data["item"], "item"),
                store=_lookup(Store, data["store"], "store"),
                quantity=data["quantity"],
                increase=data["increase"],
                reason=data["reason"],
                moved_on=data.get("moved_on"),
                user=request.user,
            )
        except InventoryError as exc:
            return _error(exc)
        return Response(
            StockMovementSerializer(movement).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=TransferStockSerializer, responses=None)
    @action(detail=False, methods=["post"])
    def transfer(self, request):
        serializer = TransferStockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            result = stock_service.transfer_stock(
                item=_lookup(Item, data["item"], "item"),
                from_store=_lookup(Store, data["from_store"], "store"),
                to_store=_lookup(Store, data["to_store"], "store"),
                quantity=data["quantity"],
                moved_on=data.get("moved_on"),
                note=data.get("note", ""),
                user=request.user,
            )
        except InventoryError as exc:
            return _error(exc)
        return Response(
            {
                "out": StockMovementSerializer(result["out"]).data,
                "in": StockMovementSerializer(result["in"]).data,
            },
            status=status.HTTP_201_CREATED,
        )


class ItemIssueViewSet(viewsets.ModelViewSet):
    queryset = ItemIssue.objects.select_related("item", "store", "issued_to")
    serializer_class = ItemIssueSerializer
    permission_classes = [HasModulePermission]
    permission_module = "inventory.issue"
    search_fields = ("item__code", "item__name", "issued_to__first_name")
    filterset_fields = ("item", "store", "issued_to")
    ordering_fields = ("issued_on", "due_on")
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {"return_item": "change"}

    def get_queryset(self):
        queryset = super().get_queryset()
        outstanding = self.request.query_params.get("outstanding")
        if outstanding == "true":
            queryset = queryset.filter(
                returned_quantity__lt=F("quantity")
            )
        elif outstanding == "false":
            queryset = queryset.filter(
                returned_quantity__gte=F("quantity")
            )
        return queryset

    def create(self, request, *args, **kwargs):
        serializer = IssueItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.staff.models import StaffProfile

        try:
            issue = stock_service.issue_item(
                item=_lookup(Item, data["item"], "item"),
                store=_lookup(Store, data["store"], "store"),
                issued_to=_lookup(StaffProfile, data["issued_to"], "staff member"),
                quantity=data["quantity"],
                issued_on=data.get("issued_on"),
                due_on=data.get("due_on"),
                note=data.get("note", ""),
                user=request.user,
            )
        except InventoryError as exc:
            return _error(exc)
        return Response(ItemIssueSerializer(issue).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReturnItemSerializer, responses=ItemIssueSerializer)
    @action(detail=True, methods=["post"], url_path="return")
    def return_item(self, request, pk=None):
        """
        Take issued stock back. `returned_on` goes to its own field and `due_on`
        is untouched — and there is no flag to invert.
        """
        serializer = ReturnItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            issue = stock_service.return_item(
                issue=self.get_object(),
                quantity=data.get("quantity"),
                returned_on=data.get("returned_on"),
                note=data.get("note", ""),
                user=request.user,
            )
        except InventoryError as exc:
            return _error(exc)
        return Response(ItemIssueSerializer(issue).data)



class StockReportView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "inventory.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("store", int),
            OpenApiParameter("category", int),
            OpenApiParameter("low", str, description="Pass `true` for reorder only."),
            OpenApiParameter("as_of", str),
            OpenApiParameter("export", str),
        ],
        responses=StockRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error
        store_id, error = _id_param(request, "store")
        if error:
            return error
        category_id, error = _id_param(request, "category")
        if error:
            return error

        store = Store.objects.filter(pk=store_id).first() if store_id else None
        category = (
            ItemCategory.objects.filter(pk=category_id).first() if category_id else None
        )

        result = stock_service.stock_report(
            store=store,
            category=category,
            low_only=request.query_params.get("low") == "true",
            as_of=as_of,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "stock.csv",
                ["Code", "Item", "Category", "Unit", "On hand", "Reorder level",
                 "Unit cost", "Value"],
                [
                    [r["code"], r["name"], r["category"], r["unit"], r["on_hand"],
                     r["reorder_level"], r["unit_cost"], r["value"]]
                    for r in result["rows"]
                ]
                + [["", "TOTAL", "", "", "", "", "", result["total_value"]]],
            )
        return Response(stringify_decimals(result))


class MovementLedgerView(APIView):
    permission_classes = [HasModulePermission]
    permission_module = "inventory.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("item", int, required=True),
            OpenApiParameter("store", int),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=StockLedgerRowSerializer(many=True),
    )
    def get(self, request):
        item_id, error = _id_param(request, "item")
        if error:
            return error
        item = Item.objects.filter(pk=item_id).first() if item_id else None
        if item is None:
            return build_error(
                "item_required", "Pass ?item=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        store_id, error = _id_param(request, "store")
        if error:
            return error
        store = Store.objects.filter(pk=store_id).first() if store_id else None
        result = stock_service.movement_ledger(
            item=item, store=store, date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"stock-ledger-{item.code}.csv",
                ["Date", "Movement", "Store", "Quantity", "Reference", "Balance"],
                [
                    [r["date"], r["kind_display"], r["store"], r["quantity"],
                     r["reference"], r["balance"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class OutstandingIssuesView(APIView):
    """What is actually out with whom — the report legacy's flag made impossible."""

    permission_classes = [HasModulePermission]
    permission_module = "inventory.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("as_of", str), OpenApiParameter("export", str)],
        responses=OutstandingIssueRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        result = stock_service.outstanding_issues(as_of=as_of)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "outstanding-issues.csv",
                ["Code", "Item", "Store", "Issued to", "Issued", "Due",
                 "Quantity", "Returned", "Outstanding", "Days overdue"],
                [
                    [r["code"], r["item"], r["store"], r["issued_to"],
                     r["issued_on"], r["due_on"] or "", r["quantity"],
                     r["returned"], r["outstanding"], r["days_overdue"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))
