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
from apps.finance.models import CostCentre
from apps.fleet.models import OdometerReading, Vehicle
from apps.fleet.serializers import (
    CostCentreAnalysisRowSerializer,
    CostCentreSerializer,
    OdometerReadingSerializer,
    RegisterVehicleSerializer,
    RetireVehicleSerializer,
    VehicleExpenseRowSerializer,
    VehicleSerializer,
)
from apps.fleet.services import fleet_service
from apps.fleet.services.fleet_service import FleetError


def _error(exc: FleetError):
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


class CostCentreViewSet(viewsets.ModelViewSet):
    """
    The ledger's analysis dimension.

    Vehicle cost centres are created with their vehicle and are read-only here —
    deleting one would orphan a vehicle's entire expense history.
    """

    queryset = CostCentre.objects.all()
    serializer_class = CostCentreSerializer
    permission_classes = [HasModulePermission]
    permission_module = "costing.cost_centre"
    search_fields = ("code", "name")
    filterset_fields = ("kind", "is_active")

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    def destroy(self, request, *args, **kwargs):
        centre = self.get_object()
        if centre.kind == CostCentre.Kind.VEHICLE:
            return build_error(
                "vehicle_cost_centre",
                "This cost centre belongs to a vehicle. Retire the vehicle instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if centre.lines.exists():
            return build_error(
                "cost_centre_in_use",
                f"{centre.code} has ledger entries and cannot be deleted. "
                "Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class VehicleViewSet(viewsets.ModelViewSet):
    queryset = Vehicle.objects.select_related("cost_centre", "driver", "asset")
    serializer_class = VehicleSerializer
    permission_classes = [HasModulePermission]
    permission_module = "fleet.vehicle"
    search_fields = ("registration", "make", "model")
    filterset_fields = ("status",)
    ordering_fields = ("registration",)
    permission_action_map = {"retire": "change", "expenses": "view"}
    permission_module_map = {"expenses": "fleet.expense"}

    def create(self, request, *args, **kwargs):
        serializer = RegisterVehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            vehicle = fleet_service.register_vehicle(
                registration=data["registration"],
                make=data.get("make", ""),
                model=data.get("model", ""),
                manufacture_year=data.get("manufacture_year"),
                driver_id=data.get("driver"),
                asset_id=data.get("asset"),
                capacity=data.get("capacity"),
                note=data.get("note", ""),
                user=request.user,
            )
        except FleetError as exc:
            return _error(exc)
        return Response(VehicleSerializer(vehicle).data, status=status.HTTP_201_CREATED)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)

    @extend_schema(request=RetireVehicleSerializer, responses=VehicleSerializer)
    @action(detail=True, methods=["post"])
    def retire(self, request, pk=None):
        """Take a vehicle off the road. Never deleted — its costs are history."""
        serializer = RetireVehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vehicle = fleet_service.retire_vehicle(
            vehicle=self.get_object(),
            status=serializer.validated_data["status"],
            user=request.user,
        )
        return Response(VehicleSerializer(vehicle).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=None,
    )
    @action(detail=True, methods=["get"])
    def expenses(self, request, pk=None):
        """Every ledger line booked against this vehicle."""
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        vehicle = self.get_object()
        result = fleet_service.expense_detail(
            vehicle=vehicle, date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"vehicle-{vehicle.registration}.csv",
                ["Date", "Entry", "Account", "Narration", "Debit", "Credit"],
                [
                    [r["date"], r["entry"], f"{r['account_code']} {r['account_name']}",
                     r["narration"], r["debit"], r["credit"]]
                    for r in result["rows"]
                ],
            )
        return Response(stringify_decimals(result))


class OdometerReadingViewSet(viewsets.ModelViewSet):
    queryset = OdometerReading.objects.select_related("vehicle")
    serializer_class = OdometerReadingSerializer
    permission_classes = [HasModulePermission]
    permission_module = "fleet.vehicle"
    filterset_fields = ("vehicle", "read_on")
    ordering_fields = ("read_on",)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            reading = fleet_service.record_reading(
                vehicle=data["vehicle"],
                read_on=data["read_on"],
                kilometres=data["kilometres"],
                note=data.get("note", ""),
                user=request.user,
            )
        except FleetError as exc:
            return _error(exc)
        return Response(
            OdometerReadingSerializer(reading).data, status=status.HTTP_201_CREATED
        )


class VehicleExpenseView(APIView):
    """
    What each vehicle cost, with cost per kilometre.

    "All vehicles" means every vehicle cost centre and nothing else. Legacy's
    equivalent dropped the filter and returned the whole cash book.
    """

    permission_classes = [HasModulePermission]
    permission_module = "fleet.expense"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("vehicle", int, description="Omit for all vehicles."),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=VehicleExpenseRowSerializer(many=True),
    )
    def get(self, request):
        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        vehicle = None
        raw = request.query_params.get("vehicle")
        if raw:
            vehicle = Vehicle.objects.filter(pk=raw).first()
            if vehicle is None:
                return build_error(
                    "vehicle_not_found",
                    "No such vehicle.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

        result = fleet_service.expense_summary(
            date_from=date_from, date_to=date_to, vehicle=vehicle
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "vehicle-expenses.csv",
                ["Registration", "Vehicle", "Status", "Spend", "Kilometres", "Cost per km"],
                [
                    [r["registration"], r["description"], r["status"], r["spend"],
                     r["kilometres"] if r["kilometres"] is not None else "",
                     r["cost_per_km"] if r["cost_per_km"] is not None else ""]
                    for r in result["rows"]
                ]
                + [["", "TOTAL", "", result["total"], "", ""]],
            )
        return Response(stringify_decimals(result))


class CostCentreAnalysisView(APIView):
    """
    Spend by cost centre, of any kind.

    The general form of the vehicle report — because the dimension lives on the
    journal line, analysing spend by department or project needs no new module.
    """

    permission_classes = [HasModulePermission]
    permission_module = "costing.analysis"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("kind", str, description="vehicle, department, project…"),
            OpenApiParameter("date_from", str),
            OpenApiParameter("date_to", str),
            OpenApiParameter("export", str),
        ],
        responses=CostCentreAnalysisRowSerializer(many=True),
    )
    def get(self, request):
        from apps.finance.services import ledger_service

        date_from, error = _date_param(request, "date_from")
        if error:
            return error
        date_to, error = _date_param(request, "date_to")
        if error:
            return error

        kind = request.query_params.get("kind")
        valid = {choice[0] for choice in CostCentre.Kind.choices}
        if kind and kind not in valid:
            return build_error(
                "invalid_kind",
                f"kind must be one of {', '.join(sorted(valid))}.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        result = ledger_service.cost_centre_analysis(
            kind=kind, date_from=date_from, date_to=date_to
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "cost-centre-analysis.csv",
                ["Code", "Cost centre", "Kind", "Debit", "Credit", "Net"],
                [
                    [r["code"], r["name"], r["kind"], r["debit"], r["credit"], r["net"]]
                    for r in result["rows"]
                ]
                + [
                    ["", "TOTAL", "", result["total_debit"], result["total_credit"],
                     result["total_net"]]
                ],
            )
        return Response(stringify_decimals(result))
