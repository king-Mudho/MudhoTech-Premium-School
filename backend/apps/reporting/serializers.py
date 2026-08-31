from rest_framework import serializers


class ReportEntrySerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    description = serializers.CharField()
    group = serializers.CharField()
    group_name = serializers.CharField()
    path = serializers.CharField()
    module = serializers.CharField()
    action = serializers.CharField()
    parameters = serializers.ListField(child=serializers.CharField())
    exportable = serializers.BooleanField()


class ReportGroupSerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    reports = ReportEntrySerializer(many=True)


class AccountLineSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    amount = serializers.CharField()


class CashFlowOperatingSerializer(serializers.Serializer):
    surplus = serializers.CharField()
    non_cash_charges = AccountLineSerializer(many=True)
    non_cash_total = serializers.CharField()
    working_capital_assets = AccountLineSerializer(many=True)
    working_capital_liabilities = AccountLineSerializer(many=True)
    working_capital_total = serializers.CharField()
    total = serializers.CharField()


class CashFlowSectionSerializer(serializers.Serializer):
    rows = AccountLineSerializer(many=True)
    total = serializers.CharField()


class UnclassifiedSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    amount = serializers.CharField()
    hint = serializers.CharField()


class CashFlowSerializer(serializers.Serializer):
    """
    ★ `reconciles` is the field that matters. Legacy's statements printed their
    totals and never compared anything.
    """

    date_from = serializers.DateField()
    date_to = serializers.DateField()
    operating = CashFlowOperatingSerializer()
    investing = CashFlowSectionSerializer()
    financing = CashFlowSectionSerializer()
    opening_cash = serializers.CharField()
    closing_cash = serializers.CharField()
    movement = serializers.CharField()
    explained = serializers.CharField()
    difference = serializers.CharField()
    reconciles = serializers.BooleanField()
    unclassified = UnclassifiedSerializer(many=True)
    cash_accounts = serializers.IntegerField()


class ConsistencyCheckSerializer(serializers.Serializer):
    name = serializers.CharField()
    passed = serializers.BooleanField()
    expected = serializers.CharField(allow_null=True)
    actual = serializers.CharField(allow_null=True)
    note = serializers.CharField()


class StatementPackSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    trial_balance = serializers.DictField()
    income_statement = serializers.DictField()
    balance_sheet = serializers.DictField()
    cash_flow = CashFlowSerializer()
    checks = ConsistencyCheckSerializer(many=True)
    consistent = serializers.BooleanField()


class AssetListingRowSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    serial_number = serializers.CharField()
    location = serializers.CharField()
    purchase_date = serializers.DateField()
    cost = serializers.CharField()
    accumulated_depreciation = serializers.CharField()
    impairment = serializers.CharField()
    net_book_value = serializers.CharField()
    status = serializers.CharField()


class AssetListingGroupSerializer(serializers.Serializer):
    label = serializers.CharField()
    count = serializers.IntegerField()
    rows = AssetListingRowSerializer(many=True)
    cost = serializers.CharField()
    accumulated_depreciation = serializers.CharField()
    impairment = serializers.CharField()
    net_book_value = serializers.CharField()


class AssetListingSerializer(serializers.Serializer):
    group_by = serializers.CharField()
    group_label = serializers.CharField()
    groups = AssetListingGroupSerializer(many=True)
    total_assets = serializers.IntegerField()
    total_cost = serializers.CharField()
    total_accumulated_depreciation = serializers.CharField()
    total_impairment = serializers.CharField()
    total_net_book_value = serializers.CharField()


class ImpairmentRowSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    asset_code = serializers.CharField()
    asset_name = serializers.CharField()
    category = serializers.CharField()
    impairment_date = serializers.DateField()
    carrying_amount = serializers.CharField()
    recoverable_amount = serializers.CharField()
    loss = serializers.CharField()
    reason = serializers.CharField()
    posted = serializers.BooleanField()


class ImpairmentReportSerializer(serializers.Serializer):
    date_from = serializers.DateField(allow_null=True)
    date_to = serializers.DateField(allow_null=True)
    rows = ImpairmentRowSerializer(many=True)
    total = serializers.IntegerField()
    total_loss = serializers.CharField()


class ImpairAssetSerializer(serializers.Serializer):
    """Recording a write-down."""

    asset = serializers.IntegerField()
    recoverable_amount = serializers.DecimalField(max_digits=18, decimal_places=4)
    reason = serializers.CharField(max_length=300)
    impairment_date = serializers.DateField(required=False, allow_null=True)
