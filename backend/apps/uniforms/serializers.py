from rest_framework import serializers

from apps.uniforms.models import (
    SaleAllocation,
    UniformPayment,
    UniformProduct,
    UniformSale,
    UniformSaleLine,
    UniformVariant,
)

MONEY = {"max_digits": 18, "decimal_places": 4}


class UniformProductSerializer(serializers.ModelSerializer):
    variant_count = serializers.IntegerField(source="variants.count", read_only=True)

    class Meta:
        model = UniformProduct
        fields = ("id", "code", "name", "description", "is_active", "variant_count")


class UniformVariantSerializer(serializers.ModelSerializer):
    product_code = serializers.CharField(source="product.code", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    item_code = serializers.CharField(source="item.code", read_only=True)
    unit_cost = serializers.DecimalField(source="item.unit_cost", read_only=True, **MONEY)
    reorder_level = serializers.IntegerField(source="item.reorder_level", read_only=True)
    label = serializers.CharField(read_only=True)
    on_hand = serializers.SerializerMethodField()

    class Meta:
        model = UniformVariant
        fields = (
            "id", "product", "product_code", "product_name", "item", "item_code",
            "size", "colour", "style", "gender", "selling_price", "unit_cost",
            "reorder_level", "is_active", "label", "on_hand",
        )
        # The stock item is created with the variant; it is never repointed.
        read_only_fields = ("item",)

    def get_on_hand(self, obj) -> int:
        from apps.inventory.services import stock_service

        return stock_service.stock_on_hand(obj.item)


class CreateVariantSerializer(serializers.Serializer):
    product = serializers.IntegerField()
    size = serializers.CharField(required=False, allow_blank=True, default="", max_length=32)
    colour = serializers.CharField(required=False, allow_blank=True, default="", max_length=32)
    style = serializers.CharField(required=False, allow_blank=True, default="", max_length=32)
    gender = serializers.ChoiceField(
        choices=["any", "boy", "girl"], required=False, default="any"
    )
    selling_price = serializers.DecimalField(**MONEY)
    unit_cost = serializers.DecimalField(required=False, default=0, **MONEY)
    reorder_level = serializers.IntegerField(required=False, default=0, min_value=0)


class VariantPricingSerializer(serializers.Serializer):
    """Price and cost are set separately: one is the shop's, one is the store's."""

    selling_price = serializers.DecimalField(required=False, **MONEY)
    unit_cost = serializers.DecimalField(required=False, **MONEY)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                "Pass selling_price, unit_cost, or both."
            )
        return attrs


class UniformSaleLineSerializer(serializers.ModelSerializer):
    variant_label = serializers.CharField(source="variant.label", read_only=True)
    item_code = serializers.CharField(source="variant.item.code", read_only=True)

    class Meta:
        model = UniformSaleLine
        fields = (
            "id", "sale", "variant", "variant_label", "item_code", "quantity",
            "unit_price", "discount_amount", "line_total", "unit_cost",
        )
        # ★ `line_total` is computed. Legacy stored whatever the form posted and
        # never multiplied by quantity at all.
        read_only_fields = ("sale", "unit_price", "line_total", "unit_cost")


class UniformSaleSerializer(serializers.ModelSerializer):
    lines = UniformSaleLineSerializer(many=True, read_only=True)
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    balance = serializers.DecimalField(read_only=True, **MONEY)
    change_due = serializers.DecimalField(read_only=True, **MONEY)
    sold_by_name = serializers.CharField(source="sold_by.get_full_name", read_only=True)

    class Meta:
        model = UniformSale
        fields = (
            "id", "number", "learner", "learner_name", "customer_name", "store",
            "store_name", "sold_on", "status", "status_display", "subtotal",
            "discount_total", "total", "amount_tendered", "amount_paid",
            "balance", "change_due", "payment_method", "note", "sold_by",
            "sold_by_name", "journal_entry", "lines",
        )
        # ★ Every money field on a sale is derived. A client can post lines; it
        # cannot post a total.
        read_only_fields = (
            "number", "status", "subtotal", "discount_total", "total",
            "amount_tendered", "amount_paid", "payment_method", "sold_by",
            "journal_entry",
        )


class StartSaleSerializer(serializers.Serializer):
    store = serializers.IntegerField()
    learner = serializers.IntegerField(required=False, allow_null=True)
    customer_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=200
    )
    sold_on = serializers.DateField(required=False)


class AddLineSerializer(serializers.Serializer):
    variant = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)
    discount_amount = serializers.DecimalField(required=False, default=0, **MONEY)


class CompleteSaleSerializer(serializers.Serializer):
    """
    ★ `amount_tendered` is what the customer handed over — a different number
    from the total, which legacy conflated, and from the change, which legacy
    computed as `$sellingprice - 0`.
    """

    amount_tendered = serializers.DecimalField(required=False, default=0, **MONEY)
    payment_method = serializers.CharField(required=False, default="cash", max_length=20)
    on_account = serializers.BooleanField(required=False, default=False)


class VoidSaleSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=250)


class SaleAllocationSerializer(serializers.ModelSerializer):
    sale_number = serializers.CharField(source="sale.number", read_only=True)

    class Meta:
        model = SaleAllocation
        fields = ("id", "payment", "sale", "sale_number", "amount")
        read_only_fields = ("payment",)


class UniformPaymentSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    allocations = SaleAllocationSerializer(many=True, read_only=True)
    unallocated = serializers.SerializerMethodField()

    class Meta:
        model = UniformPayment
        fields = (
            "id", "number", "learner", "learner_name", "received_on", "amount",
            "method", "reference", "note", "received_by", "journal_entry",
            "allocations", "unallocated",
        )
        read_only_fields = ("number", "received_by", "journal_entry")

    def get_unallocated(self, obj) -> str:
        from django.db.models import Sum

        from apps.core.fields import ZERO

        allocated = obj.allocations.aggregate(t=Sum("amount"))["t"] or ZERO
        return str(obj.amount - allocated)


class AllocationInputSerializer(serializers.Serializer):
    sale = serializers.IntegerField()
    amount = serializers.DecimalField(**MONEY)


class ReceivePaymentSerializer(serializers.Serializer):
    learner = serializers.IntegerField()
    amount = serializers.DecimalField(**MONEY)
    received_on = serializers.DateField(required=False)
    method = serializers.CharField(required=False, default="cash", max_length=20)
    reference = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )
    allocations = AllocationInputSerializer(many=True, required=False)


# ------------------------------------------------------- report response shapes


class StockLevelRowSerializer(serializers.Serializer):
    variant = serializers.IntegerField()
    code = serializers.CharField()
    product = serializers.CharField()
    size = serializers.CharField()
    colour = serializers.CharField()
    style = serializers.CharField()
    gender = serializers.CharField()
    on_hand = serializers.IntegerField()
    reorder_level = serializers.IntegerField()
    below_reorder = serializers.BooleanField()
    unit_cost = serializers.CharField()
    selling_price = serializers.CharField()
    value_at_cost = serializers.CharField()
    value_at_retail = serializers.CharField()


class UniformStatementRowSerializer(serializers.Serializer):
    date = serializers.DateField()
    kind = serializers.CharField()
    reference = serializers.CharField()
    description = serializers.CharField()
    amount = serializers.CharField()
    balance = serializers.CharField()


class SalesReportRowSerializer(serializers.Serializer):
    sale = serializers.IntegerField()
    number = serializers.CharField()
    date = serializers.DateField()
    customer = serializers.CharField()
    units = serializers.IntegerField()
    total = serializers.CharField()
    cost = serializers.CharField()
    margin = serializers.CharField()
    paid = serializers.CharField()
    balance = serializers.CharField()
