from decimal import Decimal

from rest_framework import serializers

from apps.currency.models import ExchangeRate
from apps.currency.services import currency_service
from apps.schoolsettings.models import Currency


class ExchangeRateSerializer(serializers.ModelSerializer):
    currency_code = serializers.CharField(source="currency.code", read_only=True)
    #: API_CONVENTIONS §8 — decimals cross the wire as strings.
    rate = serializers.DecimalField(max_digits=18, decimal_places=8, coerce_to_string=True)

    class Meta:
        model = ExchangeRate
        fields = (
            "id",
            "currency",
            "currency_code",
            "rate",
            "effective_from",
            "source",
            "note",
            "created_at",
        )

    def validate(self, attrs):
        currency = attrs.get("currency") or getattr(self.instance, "currency", None)
        if currency is not None and currency.is_base:
            raise serializers.ValidationError(
                {
                    "currency": (
                        f"{currency.code} is the base currency; its rate is 1 by "
                        "definition and cannot be set."
                    )
                }
            )
        return attrs


class ConversionRequestSerializer(serializers.Serializer):
    """Input for the conversion preview endpoint."""

    amount = serializers.DecimalField(max_digits=18, decimal_places=4)
    from_currency = serializers.SlugRelatedField(
        slug_field="code", queryset=Currency.objects.all()
    )
    to_currency = serializers.SlugRelatedField(
        slug_field="code", queryset=Currency.objects.all()
    )
    on_date = serializers.DateField(required=False)

    def validate_amount(self, value):
        if value < Decimal("0"):
            raise serializers.ValidationError("Amount cannot be negative.")
        return value


class RateAuditSerializer(serializers.Serializer):
    """
    One row of the rate-integrity report.

    This exists because legacy's data cannot be trusted on import (OQ-4): rates
    were free text, so a row may hold something unparseable, and nothing stopped
    two rates for the same currency and day.
    """

    currency = serializers.CharField()
    effective_from = serializers.DateField()
    rate = serializers.CharField()
    issue = serializers.CharField()
    detail = serializers.CharField()


def base_currency_or_error():
    """Shared helper so views report a missing base consistently."""
    return currency_service.get_base_currency()
