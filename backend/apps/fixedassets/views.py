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
from apps.fixedassets.models import (
    Asset,
    AssetCategory,
    AssetDisposal,
    DepreciationMethod,
    DepreciationRun,
)
from apps.fixedassets.serializers import (
    AssetCategorySerializer,
    AssetDisposalSerializer,
    AssetRegisterRowSerializer,
    AssetSerializer,
    CreateRunSerializer,
    DepreciationMethodSerializer,
    DepreciationRunSerializer,
    DisposeAssetSerializer,
    RegisterAssetSerializer,
    TransferAssetSerializer,
)
from apps.fixedassets.services import asset_service, depreciation_service
from apps.fixedassets.services.depreciation_service import FixedAssetError


def _error(exc: FixedAssetError):
    """
    409 throughout: these are conflicts with the state of the register — an
    already-disposed asset, an overlapping run, an unwired category — not
    malformed input.
    """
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


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class DepreciationMethodViewSet(AuditedViewSet):
    queryset = DepreciationMethod.objects.all()
    serializer_class = DepreciationMethodSerializer
    permission_module = "fixedassets.category"
    search_fields = ("name",)
    filterset_fields = ("basis", "is_active")


class AssetCategoryViewSet(AuditedViewSet):
    queryset = AssetCategory.objects.select_related("default_method")
    serializer_class = AssetCategorySerializer
    permission_module = "fixedassets.category"
    search_fields = ("code", "name")
    filterset_fields = ("is_active",)


class AssetViewSet(viewsets.ModelViewSet):
    queryset = Asset.objects.select_related(
        "category", "method", "department", "custodian"
    )
    serializer_class = AssetSerializer
    permission_classes = [HasModulePermission]
    permission_module = "fixedassets.asset"
    search_fields = ("code", "name", "serial_number", "location")
    # No `is_deleted` filter: soft deletion is applied by the model manager, and
    # `is_deleted` is not a real column — django-filter raises on it.
    filterset_fields = ("category", "status", "department")
    ordering_fields = ("code", "purchase_date", "cost")
    permission_module_map = {"dispose": "fixedassets.disposal"}
    permission_action_map = {"dispose": "approve", "transfer": "change"}

    def create(self, request, *args, **kwargs):
        serializer = RegisterAssetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        category = AssetCategory.objects.filter(pk=data["category"]).first()
        if category is None:
            return build_error(
                "unknown_category",
                "That asset category does not exist.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        method = (
            DepreciationMethod.objects.filter(pk=data["method"]).first()
            if data.get("method")
            else None
        )

        try:
            asset = asset_service.register_asset(
                name=data["name"],
                category=category,
                cost=data["cost"],
                purchase_date=data["purchase_date"],
                in_service_date=data.get("in_service_date"),
                residual_value=data.get("residual_value") or 0,
                method=method,
                department_id=data.get("department"),
                custodian_id=data.get("custodian"),
                serial_number=data.get("serial_number", ""),
                location=data.get("location", ""),
                supplier=data.get("supplier", ""),
                description=data.get("description", ""),
                user=request.user,
            )
        except FixedAssetError as exc:
            return _error(exc)
        return Response(AssetSerializer(asset).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=DisposeAssetSerializer, responses=AssetDisposalSerializer)
    @action(detail=True, methods=["post"])
    def dispose(self, request, pk=None):
        """
        Take an asset off the register. Legacy had no disposal — only a hard
        delete that took the asset's history with it.
        """
        serializer = DisposeAssetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            disposal = asset_service.dispose_asset(
                asset=self.get_object(),
                kind=data["kind"],
                disposal_date=data["disposal_date"],
                proceeds=data.get("proceeds") or 0,
                note=data.get("note", ""),
                user=request.user,
            )
        except FixedAssetError as exc:
            return _error(exc)
        return Response(
            AssetDisposalSerializer(disposal).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=TransferAssetSerializer, responses=AssetSerializer)
    @action(detail=True, methods=["post"])
    def transfer(self, request, pk=None):
        serializer = TransferAssetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.staff.models import Department, StaffProfile

        asset = asset_service.transfer_asset(
            asset=self.get_object(),
            department=(
                Department.objects.filter(pk=data["department"]).first()
                if data.get("department")
                else None
            ),
            custodian=(
                StaffProfile.objects.filter(pk=data["custodian"]).first()
                if data.get("custodian")
                else None
            ),
            location=data.get("location"),
            user=request.user,
        )
        return Response(AssetSerializer(asset).data)


class AssetDisposalViewSet(viewsets.ReadOnlyModelViewSet):
    """Disposals are created through the asset, and are history thereafter."""

    queryset = AssetDisposal.objects.select_related("asset", "journal_entry")
    serializer_class = AssetDisposalSerializer
    permission_classes = [HasModulePermission]
    permission_module = "fixedassets.disposal"
    filterset_fields = ("kind", "disposal_date")
    ordering_fields = ("disposal_date",)


class DepreciationRunViewSet(viewsets.ModelViewSet):
    queryset = DepreciationRun.objects.select_related("journal_entry").prefetch_related(
        "charges__asset", "charges__method"
    )
    serializer_class = DepreciationRunSerializer
    permission_classes = [HasModulePermission]
    permission_module = "fixedassets.depreciation"
    filterset_fields = ("status",)
    ordering_fields = ("period_end",)
    http_method_names = ["get", "post", "delete", "head", "options"]
    permission_action_map = {"post_run": "approve", "preview": "view"}

    def create(self, request, *args, **kwargs):
        serializer = CreateRunSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        units = {int(k): v for k, v in (data.get("units") or {}).items()}
        try:
            run = depreciation_service.create_run(
                period_start=data["period_start"],
                period_end=data["period_end"],
                units_by_asset=units,
                note=data.get("note", ""),
                user=request.user,
            )
        except FixedAssetError as exc:
            return _error(exc)
        return Response(
            DepreciationRunSerializer(run).data, status=status.HTTP_201_CREATED
        )

    def destroy(self, request, *args, **kwargs):
        try:
            depreciation_service.delete_run(run=self.get_object())
        except FixedAssetError as exc:
            return _error(exc)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses=DepreciationRunSerializer)
    @action(detail=True, methods=["post"], url_path="post")
    def post_run(self, request, pk=None):
        """Post the run to the General Ledger. Legacy posted nothing."""
        try:
            run = depreciation_service.post_run(run=self.get_object(), user=request.user)
        except FixedAssetError as exc:
            return _error(exc)
        return Response(DepreciationRunSerializer(run).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("period_start", str, required=True),
            OpenApiParameter("period_end", str, required=True),
        ],
        responses=None,
    )
    @action(detail=False, methods=["get"])
    def preview(self, request):
        """
        What a run would charge, without writing anything — including the reason
        an asset charges nothing, which an operator needs to see.
        """
        period_start, error = _date_param(request, "period_start")
        if error:
            return error
        period_end, error = _date_param(request, "period_end")
        if error:
            return error
        if not period_start or not period_end:
            return build_error(
                "period_required",
                "Pass period_start and period_end.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            result = depreciation_service.preview_run(
                period_start=period_start, period_end=period_end
            )
        except FixedAssetError as exc:
            return _error(exc)
        return Response(stringify_decimals(result))


class AssetRegisterView(APIView):
    """The register with net book value — cost, accumulated depreciation, NBV."""

    permission_classes = [HasModulePermission]
    permission_module = "fixedassets.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("category", int),
            OpenApiParameter("status", str),
            OpenApiParameter("export", str, description="Pass `csv` for a download."),
        ],
        responses=AssetRegisterRowSerializer(many=True),
    )
    def get(self, request):
        category = AssetCategory.objects.filter(
            pk=request.query_params.get("category")
        ).first()
        result = asset_service.register_report(
            category=category, status=request.query_params.get("status")
        )

        if request.query_params.get("export") == "csv":
            return _csv_response(
                "asset-register.csv",
                [
                    "Code", "Asset", "Category", "Status", "Purchased",
                    "Cost", "Accumulated depreciation", "Net book value",
                    "Department", "Custodian", "Location",
                ],
                [
                    [
                        r["code"], r["name"], r["category"], r["status"],
                        r["purchase_date"], r["cost"],
                        r["accumulated_depreciation"], r["net_book_value"],
                        r["department"] or "", r["custodian"] or "", r["location"],
                    ]
                    for r in result["rows"]
                ]
                + [
                    [
                        "", "TOTAL", "", "", "",
                        result["total_cost"],
                        result["total_accumulated_depreciation"],
                        result["total_net_book_value"],
                        "", "", "",
                    ]
                ],
            )
        return Response(stringify_decimals(result))


class DepreciationScheduleView(APIView):
    """Every charge on one asset, run by run — the history legacy overwrote."""

    permission_classes = [HasModulePermission]
    permission_module = "fixedassets.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("asset", int, required=True),
            OpenApiParameter("export", str),
        ],
        responses=None,
    )
    def get(self, request):
        asset = Asset.objects.filter(pk=request.query_params.get("asset")).first()
        if asset is None:
            return build_error(
                "asset_required",
                "Pass ?asset=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        charges = (
            asset.depreciation_charges.select_related("run", "method")
            .order_by("run__period_end")
        )
        rows = [
            {
                "period_start": c.run.period_start,
                "period_end": c.run.period_end,
                "status": c.run.status,
                "method": c.method.name,
                "opening_accumulated": c.opening_accumulated,
                "amount": c.amount,
                "closing_accumulated": c.closing_accumulated,
                "net_book_value": asset.cost - c.closing_accumulated,
            }
            for c in charges
        ]
        payload = {
            "asset": {"id": asset.pk, "code": asset.code, "name": asset.name},
            "cost": asset.cost,
            "residual_value": asset.residual_value,
            "rows": rows,
        }

        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"depreciation-{asset.code}.csv",
                ["From", "To", "Status", "Method", "Opening", "Charge", "Closing", "NBV"],
                [
                    [
                        r["period_start"], r["period_end"], r["status"], r["method"],
                        r["opening_accumulated"], r["amount"],
                        r["closing_accumulated"], r["net_book_value"],
                    ]
                    for r in rows
                ],
            )
        return Response(stringify_decimals(payload))
