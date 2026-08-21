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
from apps.transport.models import Route, TransportAllocation, VehicleAssignment
from apps.transport.serializers import (
    AllocateRouteSerializer,
    AssignVehicleSerializer,
    ChangeRouteSerializer,
    ChargeRouteSerializer,
    ChargeTermSerializer,
    EndRideSerializer,
    ReleaseVehicleSerializer,
    RouteSerializer,
    RouteSummaryRowSerializer,
    TransportAllocationSerializer,
    TransportChargeSerializer,
    TransportHistoryRowSerializer,
    TransportRollRowSerializer,
    UnchargedRiderRowSerializer,
    VehicleAssignmentSerializer,
)
from apps.transport.services import transport_service
from apps.transport.services.transport_service import TransportError


def _error(exc: TransportError):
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
        raise TransportError("not_found", f"That {label} does not exist.")
    return obj


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class RouteViewSet(AuditedViewSet):
    queryset = Route.objects.all()
    serializer_class = RouteSerializer
    permission_module = "transport.route"
    search_fields = ("code", "title")
    filterset_fields = ("is_active",)
    ordering_fields = ("code", "title", "fare")

    def destroy(self, request, *args, **kwargs):
        """A route anyone has ridden or any bus has served keeps its history."""
        route = self.get_object()
        if route.allocations.exists() or route.vehicle_assignments.exists():
            return build_error(
                "route_in_use",
                f"{route.title} has riders or vehicle history and cannot be "
                "deleted. Deactivate it instead.",
                status_code=status.HTTP_409_CONFLICT,
            )
        return super().destroy(request, *args, **kwargs)


class VehicleAssignmentViewSet(viewsets.ModelViewSet):
    """
    Which bus serves which route.

    ★ `admin/Vehroute.php` has **one permission check across four methods** —
    `edit($id)` and `delete($id)` have none.
    """

    queryset = VehicleAssignment.objects.select_related(
        "route", "vehicle", "vehicle__driver"
    )
    serializer_class = VehicleAssignmentSerializer
    permission_classes = [HasModulePermission]
    permission_module = "transport.vehicle"
    search_fields = ("route__title", "vehicle__registration")
    filterset_fields = ("route", "vehicle")
    ordering_fields = ("effective_from",)
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {"release": "change"}

    def get_queryset(self):
        queryset = super().get_queryset()
        current = self.request.query_params.get("current")
        if current == "true":
            queryset = queryset.filter(effective_to__isnull=True)
        elif current == "false":
            queryset = queryset.filter(effective_to__isnull=False)
        return queryset

    @extend_schema(
        parameters=[OpenApiParameter("current", str)],
        request=AssignVehicleSerializer,
        responses=VehicleAssignmentSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = AssignVehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.fleet.models import Vehicle

        try:
            assignment = transport_service.assign_vehicle(
                route=_lookup(Route, data["route"], "route"),
                vehicle=_lookup(Vehicle, data["vehicle"], "vehicle"),
                effective_from=data.get("effective_from"),
                note=data.get("note", ""),
                user=request.user,
            )
        except TransportError as exc:
            return _error(exc)
        return Response(
            VehicleAssignmentSerializer(assignment).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        request=ReleaseVehicleSerializer, responses=VehicleAssignmentSerializer
    )
    @action(detail=True, methods=["post"])
    def release(self, request, pk=None):
        """Take a bus off a route, keeping the fact that it served it."""
        serializer = ReleaseVehicleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            assignment = transport_service.release_vehicle(
                assignment=self.get_object(),
                effective_to=serializer.validated_data.get("effective_to"),
                user=request.user,
            )
        except TransportError as exc:
            return _error(exc)
        return Response(VehicleAssignmentSerializer(assignment).data)


class TransportAllocationViewSet(viewsets.ModelViewSet):
    """
    Who rides which route.

    ★ MKS had `students.vehroute_id int(11)`, set to `0` when blank: one integer
    on the learner, no dates, no history, pointing at a *bus* rather than a
    route.
    """

    queryset = TransportAllocation.objects.select_related(
        "learner", "route", "academic_year"
    ).prefetch_related("charges__term")
    serializer_class = TransportAllocationSerializer
    permission_classes = [HasModulePermission]
    permission_module = "transport.allocation"
    search_fields = (
        "learner__first_name", "learner__last_name", "learner__admission_no",
        "route__title", "pickup_point",
    )
    filterset_fields = ("route", "academic_year", "learner")
    ordering_fields = ("started_on", "ended_on", "fare")
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {
        "end_ride": "change",
        "change_route": "change",
        # Charging raises money onto a learner's invoice and posts to the ledger.
        "charge": "approve",
        "charge_route": "approve",
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        current = self.request.query_params.get("current")
        if current == "true":
            queryset = queryset.filter(ended_on__isnull=True)
        elif current == "false":
            queryset = queryset.filter(ended_on__isnull=False)
        return queryset

    @extend_schema(
        parameters=[OpenApiParameter("current", str)],
        request=AllocateRouteSerializer,
        responses=TransportAllocationSerializer,
    )
    def create(self, request, *args, **kwargs):
        serializer = AllocateRouteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner
        from apps.schoolsettings.models import AcademicYear

        try:
            allocation = transport_service.allocate(
                learner=_lookup(Learner, data["learner"], "learner"),
                route=_lookup(Route, data["route"], "route"),
                academic_year=_lookup(
                    AcademicYear, data["academic_year"], "academic year"
                ),
                started_on=data.get("started_on"),
                pickup_point=data.get("pickup_point", ""),
                fare=data.get("fare"),
                note=data.get("note", ""),
                user=request.user,
            )
        except TransportError as exc:
            return _error(exc)
        return Response(
            TransportAllocationSerializer(allocation).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=EndRideSerializer, responses=TransportAllocationSerializer)
    @action(detail=True, methods=["post"], url_path="end")
    def end_ride(self, request, pk=None):
        """The learner stops riding. `started_on` is untouched."""
        serializer = EndRideSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            allocation = transport_service.end_ride(
                allocation=self.get_object(),
                ended_on=data.get("ended_on"),
                reason=data.get("reason", ""),
                user=request.user,
            )
        except TransportError as exc:
            return _error(exc)
        return Response(TransportAllocationSerializer(allocation).data)

    @extend_schema(
        request=ChangeRouteSerializer, responses=TransportAllocationSerializer
    )
    @action(detail=False, methods=["post"], url_path="change-route")
    def change_route(self, request):
        serializer = ChangeRouteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.learners.models import Learner

        try:
            allocation = transport_service.change_route(
                learner=_lookup(Learner, data["learner"], "learner"),
                to_route=_lookup(Route, data["to_route"], "route"),
                moved_on=data.get("moved_on"),
                reason=data.get("reason", ""),
                pickup_point=data.get("pickup_point", ""),
                user=request.user,
            )
        except TransportError as exc:
            return _error(exc)
        return Response(
            TransportAllocationSerializer(allocation).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=ChargeTermSerializer, responses=TransportChargeSerializer)
    @action(detail=True, methods=["post"])
    def charge(self, request, pk=None):
        """
        ★ Raise a term's fare onto the learner's fee invoice.

        Legacy billed transport through `student_transport_fees`, a parallel fee
        table with three `float(10,2)` money columns that the fee ledger knew
        nothing about.
        """
        serializer = ChargeTermSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.schoolsettings.models import AcademicTerm

        try:
            charge = transport_service.charge_term(
                allocation=self.get_object(),
                term=_lookup(AcademicTerm, data["term"], "term"),
                amount=data.get("amount"),
                user=request.user,
            )
        except TransportError as exc:
            return _error(exc)
        return Response(
            TransportChargeSerializer(charge).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=ChargeRouteSerializer, responses=None)
    @action(detail=False, methods=["post"], url_path="charge-route")
    def charge_route(self, request):
        """
        Charge every current rider on a route. Reports what it could not do
        rather than stopping at the first refusal.
        """
        serializer = ChargeRouteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.schoolsettings.models import AcademicTerm

        try:
            result = transport_service.charge_route(
                route=_lookup(Route, data["route"], "route"),
                term=_lookup(AcademicTerm, data["term"], "term"),
                user=request.user,
            )
        except TransportError as exc:
            return _error(exc)
        return Response(stringify_decimals(result), status=status.HTTP_201_CREATED)


class TransportRollView(APIView):
    """
    ★ The report this module exists to put behind a permission.

    `studenttransportdetails()` and `printTransportReport()` are the only two
    methods in `admin/Route.php` with **no `hasPrivilege` call**. They are the
    hostel pair copy-pasted — the first still says
    `$data['title'] = 'Student Hostel Details';` — carrying the commented-out
    class-teacher narrowing with them, and they select both parents' names and
    phone numbers, the learner's mobile, and the driver's contact.

    Here it needs `transport.report`, and `?mine=true` is that narrowing,
    restored and applied.
    """

    permission_classes = [HasModulePermission]
    permission_module = "transport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("route", int),
            OpenApiParameter("class_section", int),
            OpenApiParameter("as_of", str),
            OpenApiParameter(
                "mine", bool, description="Only learners in my class-sections."
            ),
            OpenApiParameter("export", str),
        ],
        responses=TransportRollRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        from apps.academics.models import ClassSection
        from apps.academics.services import structure_service

        class_ids = None
        if request.query_params.get("mine") == "true":
            class_ids = list(
                structure_service.own_class_sections(request.user).values_list(
                    "id", flat=True
                )
            )

        result = transport_service.transport_roll(
            route=Route.objects.filter(pk=request.query_params.get("route")).first(),
            class_section=ClassSection.objects.filter(
                pk=request.query_params.get("class_section")
            ).first(),
            as_of=as_of,
            class_ids=class_ids,
        )
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "transport-roll.csv",
                ["Admission no", "Name", "Route", "Pickup", "Since", "Fare",
                 "Vehicles"],
                [
                    [r["admission_no"], r["name"], r["route"], r["pickup_point"],
                     r["started_on"], r["fare"], r["vehicles"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", f"{result['total_riders']} riders", "", "", "",
                    result["total_fare"], ""]],
            )
        return Response(stringify_decimals(result))


class RouteSummaryView(APIView):
    """
    One line per route.

    The bus count is **counted** — `transport_route.no_of_vehicle` was an int
    written on create and edit that nothing ever reconciled.
    """

    permission_classes = [HasModulePermission]
    permission_module = "transport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("as_of", str), OpenApiParameter("export", str)],
        responses=RouteSummaryRowSerializer(many=True),
    )
    def get(self, request):
        as_of, error = _date_param(request, "as_of")
        if error:
            return error

        result = transport_service.route_summary(as_of=as_of)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "route-summary.csv",
                ["Code", "Route", "Fare", "Distance km", "Riders", "Vehicles",
                 "Fare total"],
                [
                    [r["code"], r["title"], r["fare"], r["distance_km"], r["riders"],
                     r["vehicles"], r["fare_total"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", "", "", "", result["total_riders"], "",
                    result["total_fare"]]],
            )
        return Response(stringify_decimals(result))


class UnchargedRidersView(APIView):
    """
    Current riders with no charge raised for a term.

    Legacy had no way to ask this: transport fees lived in their own table and
    nothing reconciled them against who was actually on a bus.
    """

    permission_classes = [HasModulePermission]
    permission_module = "transport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("term", int, required=True),
            OpenApiParameter("export", str),
        ],
        responses=UnchargedRiderRowSerializer(many=True),
    )
    def get(self, request):
        from apps.schoolsettings.models import AcademicTerm

        term = AcademicTerm.objects.filter(
            pk=request.query_params.get("term")
        ).first()
        if term is None:
            return build_error(
                "term_required", "Pass ?term=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        result = transport_service.uncharged_riders(term=term)
        if request.query_params.get("export") == "csv":
            return _csv_response(
                "uncharged-riders.csv",
                ["Admission no", "Name", "Route", "Fare"],
                [
                    [r["admission_no"], r["name"], r["route"], r["fare"]]
                    for r in result["rows"]
                ]
                + [["TOTAL", f"{result['total_uncharged']} riders", "",
                    result["total_fare"]]],
            )
        return Response(stringify_decimals(result))


class LearnerHistoryView(APIView):
    """
    Every route a learner has ridden — impossible in legacy, which held one
    value in one column and overwrote it each time it changed.
    """

    permission_classes = [HasModulePermission]
    permission_module = "transport.report"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[OpenApiParameter("learner", int, required=True)],
        responses=TransportHistoryRowSerializer(many=True),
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
            stringify_decimals(transport_service.learner_history(learner=learner))
        )
