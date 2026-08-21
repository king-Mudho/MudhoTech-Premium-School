from rest_framework import serializers

from apps.transport.models import (
    Route,
    TransportAllocation,
    TransportCharge,
    VehicleAssignment,
)

MONEY = {"max_digits": 18, "decimal_places": 4}


class RouteSerializer(serializers.ModelSerializer):
    rider_count = serializers.SerializerMethodField()
    vehicle_count = serializers.SerializerMethodField()

    class Meta:
        model = Route
        fields = (
            "id", "code", "title", "fare", "distance_km", "note", "is_active",
            "rider_count", "vehicle_count",
        )

    def get_rider_count(self, obj) -> int:
        from apps.transport.services import transport_service

        return transport_service.current_allocations(route=obj).count()

    def get_vehicle_count(self, obj) -> int:
        """Counted — legacy's `no_of_vehicle` was an int nothing maintained."""
        from apps.transport.services import transport_service

        return transport_service.current_vehicles(route=obj).count()


class VehicleAssignmentSerializer(serializers.ModelSerializer):
    route_title = serializers.CharField(source="route.title", read_only=True)
    registration = serializers.CharField(
        source="vehicle.registration", read_only=True
    )
    driver_name = serializers.CharField(source="vehicle.driver.full_name", read_only=True)
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = VehicleAssignment
        fields = (
            "id", "route", "route_title", "vehicle", "registration", "driver_name",
            "effective_from", "effective_to", "note", "is_current",
        )
        # `effective_to` is written by releasing, never by an edit.
        read_only_fields = ("effective_to",)


class AssignVehicleSerializer(serializers.Serializer):
    route = serializers.IntegerField()
    vehicle = serializers.IntegerField()
    effective_from = serializers.DateField(required=False)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class ReleaseVehicleSerializer(serializers.Serializer):
    effective_to = serializers.DateField(required=False)


class TransportChargeSerializer(serializers.ModelSerializer):
    term_name = serializers.CharField(source="term.name", read_only=True)
    invoice_number = serializers.CharField(
        source="invoice_line.invoice.number", read_only=True
    )

    class Meta:
        model = TransportCharge
        fields = (
            "id", "allocation", "term", "term_name", "invoice_line",
            "invoice_number", "amount",
        )
        read_only_fields = fields


class TransportAllocationSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    route_title = serializers.CharField(source="route.title", read_only=True)
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )
    charges = TransportChargeSerializer(many=True, read_only=True)
    #: Derived from the dates — there is no flag.
    is_current = serializers.BooleanField(read_only=True)

    class Meta:
        model = TransportAllocation
        fields = (
            "id", "learner", "learner_name", "admission_no", "route", "route_title",
            "academic_year", "academic_year_name", "fare", "pickup_point",
            "started_on", "ended_on", "end_reason", "note", "is_current", "charges",
        )
        # The fare is copied at allocation and the end date written by ending —
        # neither is a client's to set after the fact.
        read_only_fields = ("fare", "ended_on", "end_reason")


class AllocateRouteSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    route = serializers.IntegerField()
    academic_year = serializers.IntegerField()
    started_on = serializers.DateField(required=False)
    pickup_point = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    #: Overrides the route's fare for this rider only, if the school agreed one.
    fare = serializers.DecimalField(required=False, allow_null=True, **MONEY)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class EndRideSerializer(serializers.Serializer):
    ended_on = serializers.DateField(required=False)
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class ChangeRouteSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    to_route = serializers.IntegerField()
    moved_on = serializers.DateField(required=False)
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )
    pickup_point = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )


class ChargeTermSerializer(serializers.Serializer):
    term = serializers.IntegerField()
    amount = serializers.DecimalField(required=False, allow_null=True, **MONEY)


class ChargeRouteSerializer(serializers.Serializer):
    route = serializers.IntegerField()
    term = serializers.IntegerField()


# ------------------------------------------------------- report response shapes


class TransportRollRowSerializer(serializers.Serializer):
    allocation = serializers.IntegerField()
    learner = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    route = serializers.CharField()
    pickup_point = serializers.CharField()
    started_on = serializers.DateField()
    fare = serializers.CharField()
    vehicles = serializers.CharField()


class RouteSummaryRowSerializer(serializers.Serializer):
    route = serializers.IntegerField()
    code = serializers.CharField()
    title = serializers.CharField()
    fare = serializers.CharField()
    distance_km = serializers.IntegerField()
    riders = serializers.IntegerField()
    vehicles = serializers.IntegerField()
    fare_total = serializers.CharField()


class TransportHistoryRowSerializer(serializers.Serializer):
    allocation = serializers.IntegerField()
    route = serializers.CharField()
    academic_year = serializers.CharField()
    pickup_point = serializers.CharField()
    started_on = serializers.DateField()
    ended_on = serializers.DateField(allow_null=True)
    end_reason = serializers.CharField()
    fare = serializers.CharField()
    is_current = serializers.BooleanField()
    terms_charged = serializers.ListField(child=serializers.CharField())


class UnchargedRiderRowSerializer(serializers.Serializer):
    allocation = serializers.IntegerField()
    admission_no = serializers.CharField()
    name = serializers.CharField()
    route = serializers.CharField()
    fare = serializers.CharField()
