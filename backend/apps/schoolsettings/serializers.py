from rest_framework import serializers

from .models import (
    AcademicTerm,
    AcademicYear,
    Currency,
    GradeBand,
    GradeScale,
    NumberSequence,
    School,
)


class ValidatedModelSerializer(serializers.ModelSerializer):
    """Runs Model.clean() so DB-level business rules surface as field errors."""

    def validate(self, attrs):
        instance = self.instance
        if instance is None:
            instance = self.Meta.model(**attrs)
        else:
            for field, value in attrs.items():
                setattr(instance, field, value)
        instance.full_clean(exclude=self._excluded_clean_fields())
        return attrs

    def _excluded_clean_fields(self):
        # Skip fields the serializer does not manage (audit FKs etc.).
        managed = set(self.fields)
        return [
            f.name
            for f in self.Meta.model._meta.fields
            if f.name not in managed and f.name != "id"
        ]


class CurrencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Currency
        fields = ("id", "code", "name", "symbol", "decimal_places", "is_base", "is_active")
        # `is_base` is read-only here. A single partial unique index allows only
        # one base currency, so writing it directly would surface as a database
        # error rather than a clean refusal — and once exchange rates exist,
        # moving the base silently reinterprets every one of them, since they are
        # all quoted against it. The guarded `set-base` action is the only way in.
        read_only_fields = ("is_base",)

    def validate_code(self, value):
        return value.strip().upper()


class SchoolSerializer(serializers.ModelSerializer):
    base_currency_code = serializers.CharField(
        source="base_currency.code", read_only=True
    )

    class Meta:
        model = School
        # Base currency is managed by the currency service, not independently
        # through the school-profile endpoint.
        # The logo goes through `SchoolLogoView`, which checks and re-encodes it;
        # a raw file here would bypass that.
        read_only_fields = ("base_currency", "logo")
        fields = (
            "id",
            "name",
            "short_name",
            "motto",
            "email",
            "phone",
            "address",
            "website",
            "logo",
            "base_currency",
            "base_currency_code",
            "timezone_name",
            "date_format",
        )


class AcademicTermSerializer(ValidatedModelSerializer):
    year_name = serializers.CharField(source="year.name", read_only=True)

    class Meta:
        model = AcademicTerm
        fields = (
            "id",
            "year",
            "year_name",
            "name",
            "sequence",
            "start_date",
            "end_date",
            "is_current",
        )
        # BR-SYS-004. Moved only by set-current, which keeps year and term together.
        read_only_fields = ("is_current",)


class AcademicYearSerializer(ValidatedModelSerializer):
    terms = AcademicTermSerializer(many=True, read_only=True)

    class Meta:
        model = AcademicYear
        fields = ("id", "name", "start_date", "end_date", "is_current", "terms")
        read_only_fields = ("is_current",)


class GradeBandSerializer(ValidatedModelSerializer):
    class Meta:
        model = GradeBand
        fields = (
            "id",
            "scale",
            "name",
            "description",
            "mark_from",
            "mark_to",
            "points",
        )


class GradeScaleSerializer(serializers.ModelSerializer):
    bands = GradeBandSerializer(many=True, read_only=True)

    class Meta:
        model = GradeScale
        fields = ("id", "name", "description", "is_default", "is_active", "bands")


class NumberSequenceSerializer(serializers.ModelSerializer):
    next_number_preview = serializers.CharField(source="peek", read_only=True)

    class Meta:
        model = NumberSequence
        fields = (
            "id",
            "key",
            "name",
            "prefix",
            "padding",
            "next_value",
            "next_number_preview",
        )
        read_only_fields = ("key",)

    def validate_next_value(self, value):
        """
        BR-BIL-002. The counter only moves forward: winding it back would issue
        numbers that are already printed on receipts, invoices and payslips.
        """
        if self.instance is not None:
            issued_up_to = (
                NumberSequence.objects.filter(pk=self.instance.pk)
                .values_list("next_value", flat=True)
                .first()
            )
            if issued_up_to is not None and value < issued_up_to:
                raise serializers.ValidationError(
                    f"Numbers below {issued_up_to} may already be in use; "
                    "the next number can only move forward."
                )
        return value
