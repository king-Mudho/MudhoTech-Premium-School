from rest_framework import serializers

from apps.fixedassets.models import (
    Asset,
    AssetCategory,
    AssetDisposal,
    DepreciationCharge,
    DepreciationMethod,
    DepreciationRun,
)

MONEY = {"max_digits": 18, "decimal_places": 4}


class DepreciationMethodSerializer(serializers.ModelSerializer):
    class Meta:
        model = DepreciationMethod
        fields = (
            "id",
            "name",
            "basis",
            "annual_rate",
            "useful_life_years",
            "total_units",
            "initial_allowance_percent",
            "description",
            "is_active",
        )

    def validate(self, attrs):
        """
        Each basis needs its own parameter.

        Legacy let every column be blank because nothing read them — a method
        could be saved with no rate, no life and no unit count, and still
        "work", because the calculation ignored all three.
        """
        basis = attrs.get("basis") or getattr(self.instance, "basis", None)
        rate = attrs.get("annual_rate", getattr(self.instance, "annual_rate", None))
        life = attrs.get(
            "useful_life_years", getattr(self.instance, "useful_life_years", None)
        )
        units = attrs.get("total_units", getattr(self.instance, "total_units", None))

        if basis == "reducing_balance" and not rate:
            raise serializers.ValidationError(
                {"annual_rate": ["Reducing balance needs an annual rate."]}
            )
        if basis == "units_of_production" and not units:
            raise serializers.ValidationError(
                {"total_units": ["Units of production needs an expected lifetime output."]}
            )
        if basis == "straight_line" and not rate and not life:
            raise serializers.ValidationError(
                {"annual_rate": ["Straight line needs either an annual rate or a life in years."]}
            )
        return attrs


class AssetCategorySerializer(serializers.ModelSerializer):
    default_method_name = serializers.CharField(
        source="default_method.name", read_only=True, default=None
    )
    is_postable = serializers.BooleanField(read_only=True)

    class Meta:
        model = AssetCategory
        fields = (
            "id",
            "code",
            "name",
            "description",
            "default_method",
            "default_method_name",
            "asset_account",
            "accumulated_depreciation_account",
            "depreciation_expense_account",
            "is_postable",
            "is_active",
        )


class AssetSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    method_name = serializers.SerializerMethodField()
    department_name = serializers.CharField(
        source="department.name", read_only=True, default=None
    )
    custodian_name = serializers.CharField(
        source="custodian.full_name", read_only=True, default=None
    )
    cost = serializers.DecimalField(**MONEY)
    residual_value = serializers.DecimalField(required=False, **MONEY)
    is_capitalised = serializers.SerializerMethodField()

    class Meta:
        model = Asset
        fields = (
            "id",
            "code",
            "name",
            "description",
            "category",
            "category_name",
            "parent",
            "serial_number",
            "units",
            "purchase_date",
            "in_service_date",
            "cost",
            "residual_value",
            "insured_value",
            "replacement_cost",
            "method",
            "method_name",
            "department",
            "department_name",
            "custodian",
            "custodian_name",
            "location",
            "supplier",
            "status",
            "is_capitalised",
        )
        read_only_fields = ("code", "status")

    def get_method_name(self, obj) -> str | None:
        method = obj.effective_method
        return method.name if method else None

    def get_is_capitalised(self, obj) -> bool:
        return obj.acquisition_entry_id is not None


class RegisterAssetSerializer(serializers.Serializer):
    """Creating an asset goes through the service, which allocates its code."""

    name = serializers.CharField(max_length=200)
    category = serializers.IntegerField()
    cost = serializers.DecimalField(**MONEY)
    purchase_date = serializers.DateField()
    in_service_date = serializers.DateField(required=False)
    residual_value = serializers.DecimalField(required=False, default=0, **MONEY)
    method = serializers.IntegerField(required=False, allow_null=True)
    department = serializers.IntegerField(required=False, allow_null=True)
    custodian = serializers.IntegerField(required=False, allow_null=True)
    serial_number = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    location = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    supplier = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    description = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class DisposeAssetSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=["sale", "scrap", "write_off"])
    disposal_date = serializers.DateField()
    proceeds = serializers.DecimalField(required=False, default=0, **MONEY)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class TransferAssetSerializer(serializers.Serializer):
    department = serializers.IntegerField(required=False, allow_null=True)
    custodian = serializers.IntegerField(required=False, allow_null=True)
    location = serializers.CharField(required=False, allow_blank=True, max_length=150)


class AssetDisposalSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    net_book_value = serializers.DecimalField(read_only=True, **MONEY)
    gain_or_loss = serializers.DecimalField(read_only=True, **MONEY)
    journal_entry_number = serializers.CharField(
        source="journal_entry.number", read_only=True, default=None
    )

    class Meta:
        model = AssetDisposal
        fields = (
            "id",
            "asset",
            "asset_code",
            "asset_name",
            "kind",
            "disposal_date",
            "proceeds",
            "accumulated_at_disposal",
            "net_book_value",
            "gain_or_loss",
            "note",
            "journal_entry",
            "journal_entry_number",
        )


class DepreciationChargeSerializer(serializers.ModelSerializer):
    asset_code = serializers.CharField(source="asset.code", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    method_name = serializers.CharField(source="method.name", read_only=True)
    net_book_value = serializers.DecimalField(read_only=True, **MONEY)

    class Meta:
        model = DepreciationCharge
        fields = (
            "id",
            "asset",
            "asset_code",
            "asset_name",
            "method_name",
            "opening_accumulated",
            "amount",
            "closing_accumulated",
            "net_book_value",
            "units_used",
        )


class DepreciationRunSerializer(serializers.ModelSerializer):
    charges = DepreciationChargeSerializer(many=True, read_only=True)
    total = serializers.SerializerMethodField()
    journal_entry_number = serializers.CharField(
        source="journal_entry.number", read_only=True, default=None
    )

    class Meta:
        model = DepreciationRun
        fields = (
            "id",
            "period_start",
            "period_end",
            "status",
            "note",
            "posted_at",
            "journal_entry",
            "journal_entry_number",
            "charges",
            "total",
        )
        read_only_fields = ("status", "posted_at", "journal_entry")

    def get_total(self, obj) -> str:
        from django.db.models import Sum

        return str(obj.charges.aggregate(t=Sum("amount"))["t"] or "0.0000")


class CreateRunSerializer(serializers.Serializer):
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )
    #: {asset_id: units} for units-of-production assets.
    units = serializers.DictField(
        child=serializers.DecimalField(max_digits=18, decimal_places=4),
        required=False,
    )


class AssetRegisterRowSerializer(serializers.Serializer):
    """Shape of the register report, for the schema."""

    id = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField()
    category = serializers.CharField()
    status = serializers.CharField()
    purchase_date = serializers.DateField()
    cost = serializers.CharField()
    accumulated_depreciation = serializers.CharField()
    net_book_value = serializers.CharField()
    department = serializers.CharField(allow_null=True)
    custodian = serializers.CharField(allow_null=True)
    location = serializers.CharField()
