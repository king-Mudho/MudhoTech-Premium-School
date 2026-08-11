from django.contrib import admin

from .models import (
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


class PayslipLineInline(admin.TabularInline):
    model = PayslipLine
    extra = 0


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = ("number", "staff", "run", "gross_earnings", "net_pay")
    list_filter = ("run",)
    search_fields = ("number", "staff__first_name", "staff__last_name")
    inlines = [PayslipLineInline]


class StructureLineInline(admin.TabularInline):
    model = SalaryStructureLine
    extra = 0


@admin.register(SalaryStructure)
class SalaryStructureAdmin(admin.ModelAdmin):
    list_display = ("staff", "effective_from", "basic_salary", "pay_grade")
    inlines = [StructureLineInline]


admin.site.register(
    [SalaryComponent, PayrollRun, LeaveType, LeaveAllocation, LeaveRequest]
)
