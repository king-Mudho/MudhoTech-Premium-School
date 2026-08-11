from rest_framework import serializers

from apps.partners.models import (
    Partner,
    PartnerInvoice,
    PartnerInvoiceLine,
    PartnerSettlement,
    SettlementAllocation,
)

MONEY = {"max_digits": 18, "decimal_places": 4}
QTY = {"max_digits": 14, "decimal_places": 4}


class PartnerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Partner
        fields = (
            "id", "code", "name", "is_customer", "is_supplier", "email", "phone",
            "address", "tax_number", "payment_terms_days", "currency", "note",
            "is_active",
        )
        read_only_fields = ("code",)

    def validate(self, attrs):
        is_customer = attrs.get(
            "is_customer", getattr(self.instance, "is_customer", False)
        )
        is_supplier = attrs.get(
            "is_supplier", getattr(self.instance, "is_supplier", False)
        )
        if not is_customer and not is_supplier:
            raise serializers.ValidationError(
                {"is_customer": ["A partner must be a customer, a supplier, or both."]}
            )
        return attrs


class PartnerInvoiceLineSerializer(serializers.ModelSerializer):
    quantity = serializers.DecimalField(**QTY)
    unit_price = serializers.DecimalField(**MONEY)

    class Meta:
        model = PartnerInvoiceLine
        fields = (
            "id", "description", "quantity", "unit_price", "discount_percent",
            "gross", "discount_amount", "line_total", "sequence",
        )
        read_only_fields = ("gross", "discount_amount", "line_total")


class PartnerInvoiceSerializer(serializers.ModelSerializer):
    lines = PartnerInvoiceLineSerializer(many=True, read_only=True)
    partner_name = serializers.CharField(source="partner.name", read_only=True)
    partner_code = serializers.CharField(source="partner.code", read_only=True)
    balance = serializers.DecimalField(read_only=True, **MONEY)
    journal_entry_number = serializers.CharField(
        source="journal_entry.number", read_only=True, default=None
    )

    class Meta:
        model = PartnerInvoice
        fields = (
            "id", "number", "kind", "partner", "partner_name", "partner_code",
            "partner_reference", "invoice_date", "due_date", "currency",
            "description", "status", "subtotal", "discount_total", "total",
            "amount_paid", "balance", "account", "journal_entry",
            "journal_entry_number", "lines",
        )
        read_only_fields = fields


class LineInputSerializer(serializers.Serializer):
    description = serializers.CharField(max_length=400)
    quantity = serializers.DecimalField(**QTY)
    unit_price = serializers.DecimalField(**MONEY)
    discount_percent = serializers.DecimalField(
        required=False, default=0, max_digits=7, decimal_places=4
    )


class CreateInvoiceSerializer(serializers.Serializer):
    """The whole invoice in one request — header and lines together."""

    partner = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=["sales", "purchase"])
    invoice_date = serializers.DateField()
    due_date = serializers.DateField(required=False, allow_null=True)
    partner_reference = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    description = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )
    account = serializers.IntegerField(required=False, allow_null=True)
    lines = LineInputSerializer(many=True)
    issue = serializers.BooleanField(default=True)

    def validate_lines(self, value):
        if not value:
            raise serializers.ValidationError("An invoice needs at least one line.")
        return value


class AllocationInputSerializer(serializers.Serializer):
    invoice = serializers.IntegerField()
    amount = serializers.DecimalField(**MONEY)


class SettleSerializer(serializers.Serializer):
    partner = serializers.IntegerField()
    kind = serializers.ChoiceField(choices=["receipt", "payment"])
    amount = serializers.DecimalField(**MONEY)
    settled_on = serializers.DateField(required=False)
    method = serializers.CharField(required=False, default="bank_transfer", max_length=20)
    reference = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )
    allocations = AllocationInputSerializer(many=True, required=False)
    auto_allocate = serializers.BooleanField(default=False)

    def validate(self, attrs):
        if attrs.get("allocations") and attrs.get("auto_allocate"):
            raise serializers.ValidationError(
                {"auto_allocate": ["Provide explicit allocations or auto-allocate, not both."]}
            )
        return attrs


class SettlementAllocationSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.number", read_only=True)

    class Meta:
        model = SettlementAllocation
        fields = ("id", "invoice", "invoice_number", "amount")


class PartnerSettlementSerializer(serializers.ModelSerializer):
    partner_name = serializers.CharField(source="partner.name", read_only=True)
    allocations = SettlementAllocationSerializer(many=True, read_only=True)
    allocated = serializers.DecimalField(read_only=True, **MONEY)
    unallocated = serializers.DecimalField(read_only=True, **MONEY)
    journal_entry_number = serializers.CharField(
        source="journal_entry.number", read_only=True, default=None
    )

    class Meta:
        model = PartnerSettlement
        fields = (
            "id", "number", "kind", "partner", "partner_name", "settled_on",
            "amount", "method", "reference", "note", "allocations", "allocated",
            "unallocated", "journal_entry", "journal_entry_number",
        )
        read_only_fields = fields


class LinePreviewSerializer(serializers.Serializer):
    """Input for the line-total preview the UI uses."""

    quantity = serializers.DecimalField(**QTY)
    unit_price = serializers.DecimalField(**MONEY)
    discount_percent = serializers.DecimalField(
        required=False, default=0, max_digits=7, decimal_places=4
    )


class OutstandingRowSerializer(serializers.Serializer):
    invoice = serializers.IntegerField()
    number = serializers.CharField()
    kind = serializers.CharField()
    partner = serializers.CharField()
    invoice_date = serializers.DateField()
    due_date = serializers.DateField(allow_null=True)
    total = serializers.CharField()
    paid = serializers.CharField()
    balance = serializers.CharField()
    days_overdue = serializers.IntegerField()
    bucket = serializers.CharField()


class StatementRowSerializer(serializers.Serializer):
    date = serializers.DateField()
    kind = serializers.CharField()
    reference = serializers.CharField()
    description = serializers.CharField()
    amount = serializers.CharField()
    balance = serializers.CharField()
    status = serializers.CharField()
