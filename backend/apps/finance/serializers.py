from django.db import models
from rest_framework import serializers

from apps.finance.models import (
    Account,
    AccountType,
    BankReconciliation,
    FinanceSettings,
    FiscalPeriod,
    JournalEntry,
    JournalLine,
)

MONEY = {"max_digits": 18, "decimal_places": 4}


class AccountTypeSerializer(serializers.ModelSerializer):
    normal_balance = serializers.CharField(read_only=True)

    class Meta:
        model = AccountType
        fields = (
            "id",
            "name",
            "account_class",
            "normal_balance",
            "description",
            "sequence",
            "is_active",
        )


class AccountSerializer(serializers.ModelSerializer):
    type_name = serializers.CharField(source="type.name", read_only=True)
    account_class = serializers.CharField(source="type.account_class", read_only=True)
    normal_balance = serializers.CharField(read_only=True)
    parent_code = serializers.CharField(source="parent.code", read_only=True, default=None)
    is_postable = serializers.BooleanField(read_only=True)
    currency_code = serializers.CharField(
        source="currency.code", read_only=True, default=None
    )

    class Meta:
        model = Account
        fields = (
            "id",
            "code",
            "name",
            "type",
            "type_name",
            "account_class",
            "normal_balance",
            "parent",
            "parent_code",
            "description",
            "is_cash_account",
            "is_bank_account",
            "currency",
            "currency_code",
            "is_postable",
            "is_active",
        )

    def validate(self, attrs):
        if attrs.get("is_bank_account") and not attrs.get(
            "is_cash_account", getattr(self.instance, "is_cash_account", False)
        ):
            raise serializers.ValidationError(
                {"is_cash_account": ["A bank account is also a cash account."]}
            )
        parent = attrs.get("parent")
        if parent and self.instance and parent.pk == self.instance.pk:
            raise serializers.ValidationError(
                {"parent": ["An account cannot be its own parent."]}
            )
        return attrs


class FiscalPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = FiscalPeriod
        fields = (
            "id",
            "academic_year",
            "name",
            "start_date",
            "end_date",
            "is_closed",
            "closed_at",
        )
        # Closing goes through its own action, which refuses while drafts remain.
        read_only_fields = ("is_closed", "closed_at")

    def validate(self, attrs):
        start = attrs.get("start_date") or getattr(self.instance, "start_date", None)
        end = attrs.get("end_date") or getattr(self.instance, "end_date", None)
        if start and end and end < start:
            raise serializers.ValidationError(
                {"end_date": ["The period ends before it starts."]}
            )
        instance = self.instance
        moved = instance is not None and (start, end) != (instance.start_date, instance.end_date)
        # BR-FIN-017. A closed period's dates are part of what was signed off.
        if moved and instance.is_closed:
            raise serializers.ValidationError(
                {"end_date": [f"{instance.name} is closed, so its dates cannot change. Reopen it first."]}
            )
        # BR-FIN-017. Every entry must stay inside its own period.
        if moved:
            outside = instance.entries.filter(
                models.Q(entry_date__lt=start) | models.Q(entry_date__gt=end)
            ).count()
            if outside:
                raise serializers.ValidationError({"end_date": [
                    f"{outside} journal {'entry falls' if outside == 1 else 'entries fall'} outside "
                    "those dates. A period cannot shrink away from its entries."
                ]})
        # BR-FIN-017. One day, one period: otherwise a posting could land in an
        # open period while an overlapping one is closed.
        if start and end:
            clash = FiscalPeriod.objects.filter(start_date__lte=end, end_date__gte=start)
            if instance is not None:
                clash = clash.exclude(pk=instance.pk)
            clash = clash.order_by("start_date").first()
            if clash:
                raise serializers.ValidationError({"start_date": [
                    f"Those dates overlap {clash.name} ({clash.start_date} to {clash.end_date})."
                ]})
        return attrs


class JournalLineSerializer(serializers.ModelSerializer):
    account_code = serializers.CharField(source="account.code", read_only=True)
    account_name = serializers.CharField(source="account.name", read_only=True)
    debit = serializers.DecimalField(**MONEY)
    credit = serializers.DecimalField(**MONEY)

    class Meta:
        model = JournalLine
        fields = (
            "id",
            "account",
            "account_code",
            "account_name",
            "debit",
            "credit",
            "description",
            "sequence",
        )


class JournalEntrySerializer(serializers.ModelSerializer):
    lines = JournalLineSerializer(many=True, read_only=True)
    total_debit = serializers.DecimalField(read_only=True, **MONEY)
    total_credit = serializers.DecimalField(read_only=True, **MONEY)
    is_balanced = serializers.BooleanField(read_only=True)
    period_name = serializers.CharField(source="period.name", read_only=True)
    posted_by_name = serializers.CharField(
        source="posted_by.full_name", read_only=True, default=None
    )
    reversed_by_number = serializers.CharField(
        source="reversed_by.number", read_only=True, default=None
    )

    class Meta:
        model = JournalEntry
        fields = (
            "id",
            "number",
            "entry_date",
            "period",
            "period_name",
            "narration",
            "reference",
            "status",
            "source",
            "reverses",
            "reversed_by_number",
            "posted_at",
            "posted_by",
            "posted_by_name",
            "lines",
            "total_debit",
            "total_credit",
            "is_balanced",
        )
        read_only_fields = fields


class JournalLineInputSerializer(serializers.Serializer):
    account = serializers.IntegerField()
    debit = serializers.DecimalField(required=False, default=0, **MONEY)
    credit = serializers.DecimalField(required=False, default=0, **MONEY)
    description = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class CreateJournalEntrySerializer(serializers.Serializer):
    """
    A whole entry in one request.

    Legacy posted one line per HTTP request into a shared `journaltemp` table
    with no owning user, so two bookkeepers working at the same time interleaved
    their lines — and `delete_temp()` ran `empty_table()`, wiping both.
    """

    entry_date = serializers.DateField()
    narration = serializers.CharField(max_length=400)
    reference = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    lines = JournalLineInputSerializer(many=True)
    #: False leaves it as a draft the user can come back to.
    post = serializers.BooleanField(default=True)

    def validate_lines(self, value):
        if len(value) < 2:
            raise serializers.ValidationError(
                "An entry needs at least two lines — one debit and one credit."
            )
        return value


class ReverseEntrySerializer(serializers.Serializer):
    on_date = serializers.DateField(required=False)


class BankReconciliationSerializer(serializers.ModelSerializer):
    account_code = serializers.CharField(source="account.code", read_only=True)
    account_name = serializers.CharField(source="account.name", read_only=True)
    statement_balance = serializers.DecimalField(**MONEY)

    class Meta:
        model = BankReconciliation
        fields = (
            "id",
            "account",
            "account_code",
            "account_name",
            "statement_date",
            "statement_balance",
            "status",
            "completed_at",
            "note",
        )
        read_only_fields = ("status", "completed_at")


class ClearLineSerializer(serializers.Serializer):
    line = serializers.IntegerField()
    cleared_on = serializers.DateField(required=False)


class FinanceSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinanceSettings
        fields = ("auto_post_billing", "updated_at")
        read_only_fields = ("updated_at",)


# --- report response shapes, for the OpenAPI schema ------------------------


class TrialBalanceRowSerializer(serializers.Serializer):
    account_id = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField()
    account_class = serializers.CharField()
    type = serializers.CharField()
    debit = serializers.CharField()
    credit = serializers.CharField()


class LedgerRowSerializer(serializers.Serializer):
    date = serializers.DateField()
    entry = serializers.CharField()
    entry_id = serializers.IntegerField()
    narration = serializers.CharField()
    reference = serializers.CharField()
    debit = serializers.CharField()
    credit = serializers.CharField()
    balance = serializers.CharField()


class StatementLineSerializer(serializers.Serializer):
    code = serializers.CharField()
    name = serializers.CharField()
    type = serializers.CharField()
    amount = serializers.CharField()


class UnpostedDocumentSerializer(serializers.Serializer):
    kind = serializers.CharField()
    number = serializers.CharField()
    date = serializers.DateField()
    amount = serializers.CharField()
