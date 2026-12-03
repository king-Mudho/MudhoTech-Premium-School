from rest_framework import serializers

from apps.schoolsettings.models import Currency

from .models import (
    Discount,
    FeeCategory,
    FeeStructure,
    FeeStructureLine,
    FeeType,
    Invoice,
    InvoiceDiscount,
    InvoiceLine,
    Payment,
    PaymentAllocation,
    PaymentMethod,
)

#: Money always crosses the wire as a string (API_CONVENTIONS §8).
MONEY = {"max_digits": 18, "decimal_places": 4}


class FeeCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = FeeCategory
        fields = ("id", "name", "is_active")


class FeeTypeSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(
        source="category.name", read_only=True, default=None
    )

    class Meta:
        model = FeeType
        fields = (
            "id",
            "category",
            "category_name",
            "name",
            "code",
            "description",
            "is_active",
        )

    def validate_code(self, value):
        return (value or "").strip().upper()


class FeeStructureLineSerializer(serializers.ModelSerializer):
    fee_type_name = serializers.CharField(source="fee_type.name", read_only=True)

    class Meta:
        model = FeeStructureLine
        fields = ("id", "structure", "fee_type", "fee_type_name", "amount", "due_on")


class FeeStructureSerializer(serializers.ModelSerializer):
    term_name = serializers.CharField(source="term.name", read_only=True)
    academic_year_name = serializers.CharField(
        source="academic_year.name", read_only=True
    )
    class_level_name = serializers.CharField(
        source="class_level.name", read_only=True, default=None
    )
    lines = FeeStructureLineSerializer(many=True, read_only=True)
    total = serializers.DecimalField(read_only=True, **MONEY)

    class Meta:
        model = FeeStructure
        fields = (
            "id",
            "academic_year",
            "academic_year_name",
            "term",
            "term_name",
            "class_level",
            "class_level_name",
            "name",
            "description",
            "is_active",
            "lines",
            "total",
        )

    def validate(self, attrs):
        term = attrs.get("term") or getattr(self.instance, "term", None)
        year = attrs.get("academic_year") or getattr(self.instance, "academic_year", None)
        if term and year and term.year_id != year.pk:
            raise serializers.ValidationError(
                {"term": ["That term does not belong to the selected academic year."]}
            )
        return attrs


class DiscountSerializer(serializers.ModelSerializer):
    class Meta:
        model = Discount
        fields = (
            "id",
            "academic_year",
            "name",
            "code",
            "kind",
            "value",
            "description",
            "is_active",
        )

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        value = attrs.get("value", getattr(self.instance, "value", None))
        if kind == "percent" and value is not None and value > 100:
            raise serializers.ValidationError(
                {"value": ["A percentage discount cannot exceed 100."]}
            )
        return attrs


class InvoiceLineSerializer(serializers.ModelSerializer):
    fee_type_name = serializers.CharField(source="fee_type.name", read_only=True)

    class Meta:
        model = InvoiceLine
        fields = ("id", "fee_type", "fee_type_name", "description", "amount")


class InvoiceDiscountSerializer(serializers.ModelSerializer):
    discount_name = serializers.CharField(source="discount.name", read_only=True)

    class Meta:
        model = InvoiceDiscount
        fields = ("id", "discount", "discount_name", "amount", "note")


class InvoiceSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(
        source="enrolment.learner.full_name", read_only=True
    )
    admission_no = serializers.CharField(
        source="enrolment.learner.admission_no", read_only=True
    )
    class_section_label = serializers.CharField(
        source="enrolment.class_section.__str__", read_only=True
    )
    term_name = serializers.CharField(source="term.name", read_only=True)
    lines = InvoiceLineSerializer(many=True, read_only=True)
    discounts = InvoiceDiscountSerializer(many=True, read_only=True)
    amount_paid = serializers.DecimalField(read_only=True, **MONEY)
    balance = serializers.DecimalField(read_only=True, **MONEY)

    class Meta:
        model = Invoice
        fields = (
            "id",
            "number",
            "enrolment",
            "learner_name",
            "admission_no",
            "class_section_label",
            "academic_year",
            "term",
            "term_name",
            "structure",
            "issued_on",
            "due_on",
            "status",
            "note",
            "subtotal",
            "discount_total",
            "total",
            "amount_paid",
            "balance",
            "lines",
            "discounts",
        )
        read_only_fields = (
            "number",
            "subtotal",
            "discount_total",
            "total",
            "status",
        )


class PaymentAllocationSerializer(serializers.ModelSerializer):
    invoice_number = serializers.CharField(source="invoice.number", read_only=True)
    term_name = serializers.CharField(source="invoice.term.name", read_only=True)
    reason = serializers.CharField(write_only=True, required=False, max_length=500, allow_blank=False)
    expected_revision = serializers.IntegerField(write_only=True, required=False, min_value=1)

    class Meta:
        model = PaymentAllocation
        fields = ("id", "payment", "invoice", "invoice_number", "term_name", "amount", "revision", "reason", "expected_revision")
        read_only_fields = ("revision",)


class ReverseAllocationSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500, allow_blank=False)
    expected_revision = serializers.IntegerField(min_value=1)


class PaymentSerializer(serializers.ModelSerializer):
    learner_name = serializers.CharField(source="learner.full_name", read_only=True)
    admission_no = serializers.CharField(
        source="learner.admission_no", read_only=True
    )
    method_display = serializers.CharField(source="get_method_display", read_only=True)
    received_by_name = serializers.CharField(
        source="received_by.full_name", read_only=True, default=None
    )
    allocations = PaymentAllocationSerializer(many=True, read_only=True)
    allocated = serializers.DecimalField(read_only=True, **MONEY)
    unallocated = serializers.DecimalField(read_only=True, **MONEY)
    # Multi-currency. `amount` above is always the base-currency value; these
    # describe what was actually handed over, and at what rate.
    tender_currency_code = serializers.CharField(
        source="tender_currency.code", read_only=True, default=None
    )
    rate_applied = serializers.DecimalField(
        source="exchange_rate.rate",
        max_digits=18,
        decimal_places=8,
        read_only=True,
        default=None,
    )

    class Meta:
        model = Payment
        fields = (
            "id",
            "number",
            "learner",
            "learner_name",
            "admission_no",
            "received_on",
            "amount",
            "method",
            "method_display",
            "reference",
            "note",
            "received_by",
            "received_by_name",
            "allocations",
            "allocated",
            "unallocated",
            "tender_currency",
            "tender_currency_code",
            "tender_amount",
            "rate_applied",
        )
        read_only_fields = (
            "number",
            "learner",
            "received_on",
            "amount",
            "method",
            "reference",
            "received_by",
            "tender_currency",
            "tender_amount",
            "exchange_rate",
        )


class AllocationEntrySerializer(serializers.Serializer):
    """
    One invoice and how much of the receipt goes against it.

    `amount` here is always in the **base currency**, because that is what
    invoices are denominated in — even when the payment itself was tendered in
    another currency. Only `ReceivePaymentSerializer.amount` is in the tender
    currency.
    """

    invoice = serializers.IntegerField()
    amount = serializers.DecimalField(**MONEY)


class ReceivePaymentSerializer(serializers.Serializer):
    """
    The replacement for `Studentfee::addstudentfee()` — the legacy method that
    recorded money with no permission check, a hardcoded `$id = 126`, an
    unreachable branch and two undefined variables.
    """

    learner = serializers.IntegerField()
    amount = serializers.DecimalField(**MONEY)
    method = serializers.ChoiceField(
        choices=PaymentMethod.choices, default=PaymentMethod.CASH
    )
    received_on = serializers.DateField(required=False)
    reference = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")
    allocations = AllocationEntrySerializer(many=True, required=False)
    #: Spread the money across outstanding invoices, oldest first.
    auto_allocate = serializers.BooleanField(default=False)
    #: Currency actually tendered, by code. Omit for the base currency.
    #: `amount` is always expressed in this currency; the service converts it and
    #: pins the rate it used onto the payment.
    tender_currency = serializers.SlugRelatedField(
        slug_field="code",
        queryset=Currency.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("A payment must be greater than zero.")
        return value

    def validate(self, attrs):
        if attrs.get("allocations") and attrs.get("auto_allocate"):
            raise serializers.ValidationError(
                {"auto_allocate": ["Provide explicit allocations or auto-allocate, not both."]}
            )
        return attrs


class RaiseInvoicesSerializer(serializers.Serializer):
    structure = serializers.IntegerField()
    class_section = serializers.IntegerField()
    issued_on = serializers.DateField(required=False)
    due_on = serializers.DateField(required=False, allow_null=True)


class RaiseLearnerInvoiceSerializer(serializers.Serializer):
    structure = serializers.IntegerField(min_value=1)
    enrolment = serializers.IntegerField(min_value=1)
    due_on = serializers.DateField(required=False, allow_null=True)


class ApplyDiscountSerializer(serializers.Serializer):
    discount = serializers.IntegerField()
    note = serializers.CharField(required=False, allow_blank=True, default="")
