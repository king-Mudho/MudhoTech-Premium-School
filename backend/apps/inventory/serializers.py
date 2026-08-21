from rest_framework import serializers

from apps.inventory.models import (
    Item,
    ItemCategory,
    ItemIssue,
    StockMovement,
    Store,
)

MONEY = {"max_digits": 18, "decimal_places": 4}


class ItemCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemCategory
        fields = ("id", "name", "description", "is_active")


class StoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ("id", "code", "name", "description", "is_active")


class ItemSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    on_hand = serializers.SerializerMethodField()

    class Meta:
        model = Item
        fields = (
            "id", "code", "name", "category", "category_name", "unit",
            "unit_cost", "reorder_level", "description", "is_active", "on_hand",
        )

    def get_on_hand(self, obj) -> int:
        from apps.inventory.services import stock_service

        return stock_service.stock_on_hand(obj)


class StockMovementSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    signed_quantity = serializers.IntegerField(read_only=True)

    class Meta:
        model = StockMovement
        fields = (
            "id", "item", "item_code", "item_name", "store", "store_name",
            "kind", "kind_display", "quantity", "signed_quantity", "moved_on",
            "supplier", "unit_cost", "reference", "note", "issue",
        )
        read_only_fields = fields


class ReceiveStockSerializer(serializers.Serializer):
    item = serializers.IntegerField()
    store = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)
    moved_on = serializers.DateField(required=False)
    supplier = serializers.IntegerField(required=False, allow_null=True)
    unit_cost = serializers.DecimalField(required=False, allow_null=True, **MONEY)
    reference = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class AdjustStockSerializer(serializers.Serializer):
    item = serializers.IntegerField()
    store = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)
    increase = serializers.BooleanField()
    #: Required: an unexplained adjustment is indistinguishable from a loss.
    reason = serializers.CharField(max_length=400)
    moved_on = serializers.DateField(required=False)


class TransferStockSerializer(serializers.Serializer):
    item = serializers.IntegerField()
    from_store = serializers.IntegerField()
    to_store = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)
    moved_on = serializers.DateField(required=False)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class ItemIssueSerializer(serializers.ModelSerializer):
    item_code = serializers.CharField(source="item.code", read_only=True)
    item_name = serializers.CharField(source="item.name", read_only=True)
    store_name = serializers.CharField(source="store.name", read_only=True)
    issued_to_name = serializers.CharField(
        source="issued_to.full_name", read_only=True
    )
    is_outstanding = serializers.BooleanField(read_only=True)
    quantity_outstanding = serializers.IntegerField(read_only=True)
    days_overdue = serializers.SerializerMethodField()

    class Meta:
        model = ItemIssue
        fields = (
            "id", "item", "item_code", "item_name", "store", "store_name",
            "issued_to", "issued_to_name", "quantity", "issued_on", "due_on",
            "returned_on", "returned_quantity", "note", "is_outstanding",
            "quantity_outstanding", "days_overdue",
        )
        # The dates and quantities are the service's business — `due_on` in
        # particular is never overwritten by a return.
        read_only_fields = (
            "issued_on", "due_on", "returned_on", "returned_quantity",
        )

    def get_days_overdue(self, obj) -> int:
        return obj.days_overdue()


class IssueItemSerializer(serializers.Serializer):
    item = serializers.IntegerField()
    store = serializers.IntegerField()
    issued_to = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1)
    issued_on = serializers.DateField(required=False)
    #: Omit for a consumable that is not expected back.
    due_on = serializers.DateField(required=False, allow_null=True)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class ReturnItemSerializer(serializers.Serializer):
    #: Omit to return everything still out on this issue.
    quantity = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    returned_on = serializers.DateField(required=False)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class StockRowSerializer(serializers.Serializer):
    item = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField()
    category = serializers.CharField()
    unit = serializers.CharField()
    on_hand = serializers.IntegerField()
    reorder_level = serializers.IntegerField()
    below_reorder = serializers.BooleanField()
    unit_cost = serializers.CharField()
    value = serializers.CharField()


class StockLedgerRowSerializer(serializers.Serializer):
    movement = serializers.IntegerField()
    date = serializers.DateField()
    kind = serializers.CharField()
    kind_display = serializers.CharField()
    store = serializers.CharField()
    quantity = serializers.IntegerField()
    reference = serializers.CharField()
    note = serializers.CharField()
    balance = serializers.IntegerField()


class OutstandingIssueRowSerializer(serializers.Serializer):
    issue = serializers.IntegerField()
    item = serializers.CharField()
    code = serializers.CharField()
    store = serializers.CharField()
    issued_to = serializers.CharField()
    issued_on = serializers.DateField()
    due_on = serializers.DateField(allow_null=True)
    quantity = serializers.IntegerField()
    returned = serializers.IntegerField()
    outstanding = serializers.IntegerField()
    days_overdue = serializers.IntegerField()
