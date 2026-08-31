"""
The reporting endpoints.

★ Every one of them is permissioned. In legacy, **not one of the four financial
statements had a permission check**:

| Controller | `hasPrivilege` calls | Methods |
|---|---|---|
| `Balancesheet.php` | **0** | 4 |
| `Fixedassetsreports.php` | **0** | 5 |
| `Report.php` | **0** | 11 |
| `Trialbalance.php` | 2 | 6 |
| `Incomestatement.php` | 2 | 6 |
| `Cashflowstatement.php` | 2 | 5 |

And the two checks in the last three are not on the statements. They sit on
`studentacademicreport()` and `printBalanceFeesByGroup()` — methods copy-pasted
from the balance-fees report into all three controllers and gated by
`balance_fees_report`. `searchtrialbalance()`, `printtrialbalance()`,
`searchstatement()`, `printIncomestatement()` and `searchcashflows()` are
unguarded.
"""

import csv

from django.http import HttpResponse
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.reporting.serializers import (
    AssetListingSerializer,
    CashFlowSerializer,
    ImpairAssetSerializer,
    ImpairmentReportSerializer,
    ReportGroupSerializer,
    StatementPackSerializer,
)
from apps.reporting.services import (
    asset_listing_service,
    catalogue_service,
    cashflow_service,
    statement_service,
)
from apps.reporting.services.asset_listing_service import ListingError
from apps.reporting.services.statement_service import StatementError


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


def _date(request, name, *, required=False):
    raw = request.query_params.get(name)
    if not raw:
        if required:
            return None, build_error(
                "date_required",
                f"{name} is required.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return None, None
    parsed = parse_date(raw)
    if parsed is None:
        return None, build_error(
            "invalid_date",
            f"{name} must be YYYY-MM-DD.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return parsed, None


class ReportCatalogueView(APIView):
    """
    ★ Every report the system offers, with the route it lives at and the
    permission that route enforces.

    Legacy's sidebar linked seven `Fixedassetsreports` methods to a controller
    that defined four. This list is generated from the routes themselves, so a
    menu entry cannot outlive its endpoint.

    Not gated by a single module: it returns only what the caller may open, and
    an empty list is a truthful answer.
    """

    @extend_schema(
        parameters=[OpenApiParameter("group", str)],
        responses=ReportGroupSerializer(many=True),
    )
    def get(self, request):
        group = request.query_params.get("group")
        if group:
            return Response(
                catalogue_service.available_to(request.user, group=group)
            )
        return Response(catalogue_service.grouped_for(request.user))


class CashFlowView(APIView):
    """
    ★ The statement legacy could not produce.

    `searchcashflows()` has **no permission check**, and its 539-line view
    re-derived movements from fee and customer invoices rather than reading the
    ledger the cash actually sat in.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.financial"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str, required=True),
            OpenApiParameter("date_to", str, required=True),
            OpenApiParameter("export", str),
        ],
        responses=CashFlowSerializer,
    )
    def get(self, request):
        date_from, error = _date(request, "date_from", required=True)
        if error:
            return error
        date_to, error = _date(request, "date_to", required=True)
        if error:
            return error
        if date_to < date_from:
            return build_error(
                "range_backwards",
                "The end of the period is before its start.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        result = cashflow_service.cash_flow_statement(
            date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            rows = [["Operating", "Surplus", result["operating"]["surplus"]]]
            rows += [
                ["Operating", f"Add back: {row['name']}", row["amount"]]
                for row in result["operating"]["non_cash_charges"]
            ]
            rows += [
                ["Operating", f"Working capital: {row['name']}", -row["amount"]]
                for row in result["operating"]["working_capital_assets"]
            ]
            rows += [
                ["Operating", f"Working capital: {row['name']}", -row["amount"]]
                for row in result["operating"]["working_capital_liabilities"]
            ]
            rows.append(["Operating", "TOTAL", result["operating"]["total"]])
            rows += [
                ["Investing", row["name"], row["amount"]]
                for row in result["investing"]["rows"]
            ]
            rows.append(["Investing", "TOTAL", result["investing"]["total"]])
            rows += [
                ["Financing", row["name"], row["amount"]]
                for row in result["financing"]["rows"]
            ]
            rows.append(["Financing", "TOTAL", result["financing"]["total"]])
            rows.append(["", "Opening cash", result["opening_cash"]])
            rows.append(["", "Closing cash", result["closing_cash"]])
            rows.append(
                ["", "Reconciles", "yes" if result["reconciles"] else "NO"]
            )
            return _csv_response(
                "cash-flow.csv", ["Section", "Line", "Amount"], rows
            )
        return Response(stringify_decimals(result))


class StatementPackView(APIView):
    """
    ★ All four statements together, with the checks that tie them to each other.

    Legacy computed each independently and compared none of them: `trialbal.php`
    printed a debit total and a credit total side by side and never asked whether
    they were equal, and `balanceshe.php` did the same with assets against
    liabilities plus equity.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.financial"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str, required=True),
            OpenApiParameter("date_to", str, required=True),
        ],
        responses=StatementPackSerializer,
    )
    def get(self, request):
        date_from, error = _date(request, "date_from", required=True)
        if error:
            return error
        date_to, error = _date(request, "date_to", required=True)
        if error:
            return error

        try:
            result = statement_service.statement_pack(
                date_from=date_from, date_to=date_to
            )
        except StatementError as exc:
            return build_error(
                exc.code, exc.message, status_code=status.HTTP_400_BAD_REQUEST
            )
        return Response(stringify_decimals(result))


class AssetListingView(APIView):
    """
    ★ The three listings legacy's menu linked to and never built —
    `asset_type_listing`, `depreciation_method_listing` and
    `physical_location_listing` had no controller method and no view file.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.financial"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("group_by", str),
            OpenApiParameter("status", str),
            OpenApiParameter("export", str),
        ],
        responses=AssetListingSerializer,
    )
    def get(self, request):
        try:
            result = asset_listing_service.asset_listing(
                group_by=request.query_params.get("group_by", "category"),
                status=request.query_params.get("status"),
            )
        except ListingError as exc:
            return build_error(
                exc.code, exc.message, status_code=status.HTTP_400_BAD_REQUEST
            )

        if request.query_params.get("export") == "csv":
            rows = []
            for group in result["groups"]:
                for row in group["rows"]:
                    rows.append(
                        [
                            group["label"], row["code"], row["name"],
                            row["serial_number"], row["location"],
                            row["purchase_date"], row["cost"],
                            row["accumulated_depreciation"], row["impairment"],
                            row["net_book_value"],
                        ]
                    )
                rows.append(
                    [
                        group["label"], "SUBTOTAL", "", "", "", "",
                        group["cost"], group["accumulated_depreciation"],
                        group["impairment"], group["net_book_value"],
                    ]
                )
            rows.append(
                [
                    "TOTAL", "", "", "", "", "",
                    result["total_cost"],
                    result["total_accumulated_depreciation"],
                    result["total_impairment"],
                    result["total_net_book_value"],
                ]
            )
            return _csv_response(
                "asset-listing.csv",
                [
                    result["group_label"], "Code", "Name", "Serial", "Location",
                    "Purchased", "Cost", "Depreciation", "Impairment",
                    "Book value",
                ],
                rows,
            )
        return Response(stringify_decimals(result))


class AssetImpairmentView(APIView):
    """
    Assets written down, and recording a write-down.

    ★ Legacy's `$impairements` was hardcoded to `0` and never computed, and the
    "Asset Impairments" menu entry loaded the balance-sheet view with no data.
    """

    permission_classes = [HasModulePermission]
    permission_module = "reporting.financial"
    permission_module_map = {"post": "fixedassets.asset"}
    permission_action_map = {"get": "view", "post": "approve"}

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=ImpairmentReportSerializer,
    )
    def get(self, request):
        from apps.fixedassets.services import impairment_service

        date_from, error = _date(request, "date_from")
        if error:
            return error
        date_to, error = _date(request, "date_to")
        if error:
            return error

        result = impairment_service.impairment_report(
            date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "asset-impairments.csv",
                ["Asset", "Name", "Category", "Date", "Carrying", "Recoverable",
                 "Loss", "Reason"],
                [
                    [r["asset_code"], r["asset_name"], r["category"],
                     r["impairment_date"], r["carrying_amount"],
                     r["recoverable_amount"], r["loss"], r["reason"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", "", "", "", "", "", result["total_loss"], ""]],
            )
        return Response(stringify_decimals(result))

    @extend_schema(request=ImpairAssetSerializer, responses={201: None})
    def post(self, request):
        """
        ★ Writing an asset down needs `approve` on `fixedassets.asset` — it
        recognises a loss and posts to the ledger.
        """
        from apps.fixedassets.models import Asset
        from apps.fixedassets.services import impairment_service
        from apps.fixedassets.services.depreciation_service import FixedAssetError

        serializer = ImpairAssetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        asset = Asset.objects.filter(pk=data["asset"]).first()
        if asset is None:
            return build_error(
                "asset_not_found", "That asset does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        try:
            impairment = impairment_service.impair(
                asset=asset,
                recoverable_amount=data["recoverable_amount"],
                reason=data["reason"],
                impairment_date=data.get("impairment_date"),
                user=request.user,
            )
        except FixedAssetError as exc:
            return build_error(
                exc.code, exc.message, status_code=status.HTTP_409_CONFLICT
            )

        return Response(
            stringify_decimals(
                {
                    "id": impairment.pk,
                    "asset_code": asset.code,
                    "carrying_amount": impairment.carrying_amount,
                    "recoverable_amount": impairment.recoverable_amount,
                    "loss": impairment.loss,
                    "journal_entry": impairment.journal_entry_id,
                }
            ),
            status=status.HTTP_201_CREATED,
        )
