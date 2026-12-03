from rest_framework import serializers

from apps.payroll.models import (
    LeaveAllocation,
    LeaveRequest,
    LeaveType,
    PayrollRun,
    Payslip,
    PayslipLine,
    SalaryComponent,
    SalaryStructure,
    SalaryStructureLine,
)

MONEY = {"max_digits": 18, "decimal_places": 4}
DAYS = {"max_digits": 6, "decimal_places": 2}


class SalaryComponentSerializer(serializers.ModelSerializer):
    class Meta:
        model = SalaryComponent
        fields = (
            "id", "code", "name", "kind", "basis", "is_statutory", "account",
            "sequence", "is_active",
        )


class SalaryStructureLineSerializer(serializers.ModelSerializer):
    component_code = serializers.CharField(source="component.code", read_only=True)
    component_name = serializers.CharField(source="component.name", read_only=True)
    component_kind = serializers.CharField(source="component.kind", read_only=True)
    component_basis = serializers.CharField(source="component.basis", read_only=True)

    class Meta:
        model = SalaryStructureLine
        fields = (
            "id", "structure", "component", "component_code", "component_name",
            "component_kind", "component_basis", "amount", "percent",
        )


class SalaryStructureSerializer(serializers.ModelSerializer):
    lines = SalaryStructureLineSerializer(many=True, read_only=True)
    staff_name = serializers.CharField(source="staff.full_name", read_only=True)

    class Meta:
        model = SalaryStructure
        fields = (
            "id", "staff", "staff_name", "effective_from", "basic_salary",
            "pay_grade", "note", "lines",
        )


class PayslipLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayslipLine
        fields = ("id", "component", "kind", "description", "percent_applied", "amount")


class PayslipSerializer(serializers.ModelSerializer):
    lines = PayslipLineSerializer(many=True, read_only=True)
    staff_name = serializers.CharField(source="staff.full_name", read_only=True)
    employee_id = serializers.CharField(source="staff.employee_id", read_only=True)
    period = serializers.CharField(source="run.name", read_only=True)
    run_status = serializers.CharField(source="run.status", read_only=True)

    class Meta:
        model = Payslip
        fields = (
            "id", "number", "run", "period", "run_status", "staff", "staff_name",
            "employee_id", "structure", "basic", "gross_earnings",
            "total_deductions", "leave_deduction", "net_pay", "working_days",
            "unpaid_leave_days", "payment_method", "reference", "note", "lines",
        )
        # Every figure is computed by the service. None of them is ever accepted
        # from a request — which is the whole point of this module.
        read_only_fields = fields


class PayrollRunSerializer(serializers.ModelSerializer):
    payslip_count = serializers.SerializerMethodField()
    total_net = serializers.SerializerMethodField()
    journal_entry_number = serializers.CharField(
        source="journal_entry.number", read_only=True, default=None
    )

    class Meta:
        model = PayrollRun
        fields = (
            "id", "name", "period_start", "period_end", "status", "note",
            "approved_at", "paid_on", "journal_entry", "journal_entry_number",
            "payment_entry", "payslip_count", "total_net",
        )
        read_only_fields = (
            "status", "approved_at", "paid_on", "journal_entry", "payment_entry",
        )

    def get_payslip_count(self, obj) -> int:
        return obj.payslips.count()

    def get_total_net(self, obj) -> str:
        from django.db.models import Sum

        return str(obj.payslips.aggregate(t=Sum("net_pay"))["t"] or "0.0000")


class CreateRunSerializer(serializers.Serializer):
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    name = serializers.CharField(required=False, allow_blank=True, max_length=64)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class GeneratePayslipsSerializer(serializers.Serializer):
    """Optional: restrict generation to specific staff."""

    staff = serializers.ListField(child=serializers.IntegerField(), required=False)


class MarkPaidSerializer(serializers.Serializer):
    paid_on = serializers.DateField(required=False)
    cash_account = serializers.IntegerField(required=False, allow_null=True)


class LeaveTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = LeaveType
        fields = (
            "id", "code", "name", "is_paid", "default_days_per_year", "is_active",
        )

    def validate_default_days_per_year(self, value):
        if value < 0:
            raise serializers.ValidationError("Annual entitlement cannot be negative.")
        return value


class LeaveAllocationSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.full_name", read_only=True)

    class Meta:
        model = LeaveAllocation
        fields = ("id", "staff", "staff_name", "leave_type", "year", "days")

    def validate_days(self, value):
        if value < 0:
            raise serializers.ValidationError("Entitlement cannot be negative.")
        return value

    def validate_year(self, value):
        if not 1 <= value <= 9999:
            raise serializers.ValidationError("Enter a valid calendar year.")
        return value


class LeaveRequestSerializer(serializers.ModelSerializer):
    staff_name = serializers.CharField(source="staff.full_name", read_only=True)
    leave_type_name = serializers.CharField(source="leave_type.name", read_only=True)
    decided_by_name = serializers.CharField(
        source="decided_by.full_name", read_only=True, default=None
    )

    class Meta:
        model = LeaveRequest
        fields = (
            "id", "staff", "staff_name", "leave_type", "leave_type_name",
            "start_date", "end_date", "days", "reason", "status", "decided_at",
            "decided_by", "decided_by_name", "decision_note",
        )
        read_only_fields = ("status", "decided_at", "decided_by", "decision_note")


class RequestLeaveSerializer(serializers.Serializer):
    staff = serializers.IntegerField()
    leave_type = serializers.IntegerField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    #: Omit to let the server count working days.
    days = serializers.DecimalField(required=False, allow_null=True, **DAYS)
    reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class DecideLeaveSerializer(serializers.Serializer):
    approve = serializers.BooleanField()
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=400
    )


class LeaveBalanceSerializer(serializers.Serializer):
    leave_type = serializers.CharField()
    name = serializers.CharField()
    is_paid = serializers.BooleanField()
    entitlement = serializers.CharField()
    taken = serializers.CharField()
    remaining = serializers.CharField()
