from rest_framework import serializers

from apps.finance.models import CostCentre
from apps.fleet.models import OdometerReading, Vehicle

MONEY = {"max_digits": 18, "decimal_places": 4}


class CostCentreSerializer(serializers.ModelSerializer):
    class Meta:
        model = CostCentre
        fields = ("id", "code", "name", "kind", "description", "is_active")


class VehicleSerializer(serializers.ModelSerializer):
    cost_centre_code = serializers.CharField(
        source="cost_centre.code", read_only=True
    )
    driver_name = serializers.CharField(
        source="driver.full_name", read_only=True, default=None
    )
    asset_code = serializers.CharField(source="asset.code", read_only=True, default=None)

    class Meta:
        model = Vehicle
        fields = (
            "id", "registration", "make", "model", "manufacture_year", "driver",
            "driver_name", "asset", "asset_code", "cost_centre",
            "cost_centre_code", "capacity", "status", "note",
        )
        # Created with the vehicle — it is what makes spend attributable, so it
        # is never chosen or reassigned by hand.
        read_only_fields = ("cost_centre", "status")


class RegisterVehicleSerializer(serializers.Serializer):
    registration = serializers.CharField(max_length=20)
    make = serializers.CharField(required=False, allow_blank=True, default="", max_length=100)
    model = serializers.CharField(required=False, allow_blank=True, default="", max_length=100)
    manufacture_year = serializers.IntegerField(required=False, allow_null=True)
    driver = serializers.IntegerField(required=False, allow_null=True)
    asset = serializers.IntegerField(required=False, allow_null=True)
    capacity = serializers.IntegerField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, default="", max_length=250)


class RetireVehicleSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["off_road", "disposed"], default="disposed")


class OdometerReadingSerializer(serializers.ModelSerializer):
    class Meta:
        model = OdometerReading
        fields = ("id", "vehicle", "read_on", "kilometres", "note")


class VehicleExpenseRowSerializer(serializers.Serializer):
    """Shape of the vehicle expense summary, for the schema."""

    vehicle = serializers.IntegerField()
    registration = serializers.CharField()
    description = serializers.CharField()
    status = serializers.CharField()
    spend = serializers.CharField()
    kilometres = serializers.IntegerField(allow_null=True)
    cost_per_km = serializers.CharField(allow_null=True)


class CostCentreAnalysisRowSerializer(serializers.Serializer):
    cost_centre = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField()
    kind = serializers.CharField()
    debit = serializers.CharField()
    credit = serializers.CharField()
    net = serializers.CharField()
