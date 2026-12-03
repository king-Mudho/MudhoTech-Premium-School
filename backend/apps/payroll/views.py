import csv
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import ExtractYear
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import build_error
from apps.core.permissions import HasModulePermission
from apps.core.serialization import stringify_decimals
from apps.payroll.models import (
    LeaveAllocation,
    LeaveRequest,
    LeaveType,
    PayrollRun,
    Payslip,
    SalaryComponent,
    SalaryStructure,
    SalaryStructureLine,
)
from apps.payroll.serializers import (
    CreateRunSerializer,
    DecideLeaveSerializer,
    GeneratePayslipsSerializer,
    LeaveAllocationSerializer,
    LeaveBalanceSerializer,
    LeaveRequestSerializer,
    LeaveTypeSerializer,
    MarkPaidSerializer,
    PayrollRunSerializer,
    PayslipSerializer,
    RequestLeaveSerializer,
    SalaryComponentSerializer,
    SalaryStructureLineSerializer,
    SalaryStructureSerializer,
)
from apps.payroll.services import leave_service, payroll_service
from apps.payroll.services.payroll_service import PayrollError
from apps.staff.models import StaffProfile


def _error(exc: PayrollError):
    return build_error(exc.code, exc.message, status_code=status.HTTP_409_CONFLICT)


def _csv_response(filename, header, rows):
    """`?export=csv`, not `?format=csv` — DRF reserves `format`."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    writer = csv.writer(response)
    writer.writerow(header)
    writer.writerows(rows)
    return response


class AuditedViewSet(viewsets.ModelViewSet):
    permission_classes = [HasModulePermission]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        serializer.save(updated_by=self.request.user)


class SalaryComponentViewSet(AuditedViewSet):
    queryset = SalaryComponent.objects.select_related("account")
    serializer_class = SalaryComponentSerializer
    permission_classes = [HasModulePermission]
    permission_module = "payroll.component"
    search_fields = ("code", "name")
    filterset_fields = ("kind", "basis", "is_active")


class SalaryStructureViewSet(AuditedViewSet):
    queryset = SalaryStructure.objects.select_related("staff").prefetch_related(
        "lines__component"
    )
    serializer_class = SalaryStructureSerializer
    permission_module = "payroll.salary_structure"
    filterset_fields = ("staff",)
    ordering_fields = ("effective_from",)


class SalaryStructureLineViewSet(AuditedViewSet):
    queryset = SalaryStructureLine.objects.select_related("component", "structure")
    serializer_class = SalaryStructureLineSerializer
    permission_module = "payroll.salary_structure"
    filterset_fields = ("structure", "component")


class PayrollRunViewSet(viewsets.ModelViewSet):
    queryset = PayrollRun.objects.select_related("journal_entry").prefetch_related(
        "payslips"
    )
    serializer_class = PayrollRunSerializer
    permission_classes = [HasModulePermission]
    permission_module = "payroll.run"
    filterset_fields = ("status",)
    ordering_fields = ("period_end",)
    http_method_names = ["get", "post", "delete", "head", "options"]
    permission_action_map = {
        "generate": "change",
        "approve": "approve",
        "pay": "approve",
    }

    def create(self, request, *args, **kwargs):
        serializer = CreateRunSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            run = payroll_service.create_run(
                period_start=data["period_start"],
                period_end=data["period_end"],
                name=data.get("name"),
                note=data.get("note", ""),
                user=request.user,
            )
        except PayrollError as exc:
            return _error(exc)
        return Response(PayrollRunSerializer(run).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=GeneratePayslipsSerializer, responses=None)
    @action(detail=True, methods=["post"])
    def generate(self, request, pk=None):
        """
        Compute payslips. Nothing is accepted from the caller except *who* —
        every figure is derived from the salary structure in force.
        """
        serializer = GeneratePayslipsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        staff_ids = serializer.validated_data.get("staff")

        queryset = StaffProfile.objects.all()
        if staff_ids:
            queryset = queryset.filter(pk__in=staff_ids)

        try:
            result = payroll_service.generate_run(
                run=self.get_object(), staff_queryset=queryset, user=request.user
            )
        except PayrollError as exc:
            return _error(exc)
        return Response(result)

    @extend_schema(request=None, responses=PayrollRunSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        """Approve and post the cost to the ledger."""
        try:
            run = payroll_service.approve_run(run=self.get_object(), user=request.user)
        except PayrollError as exc:
            return _error(exc)
        return Response(PayrollRunSerializer(run).data)

    @extend_schema(request=MarkPaidSerializer, responses=PayrollRunSerializer)
    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        """
        Release the money. Separate from approval, because approving payroll and
        paying it are different acts by different people.
        """
        serializer = MarkPaidSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from apps.finance.models import Account

        cash_account = (
            Account.objects.filter(pk=data["cash_account"]).first()
            if data.get("cash_account")
            else None
        )
        try:
            run = payroll_service.mark_paid(
                run=self.get_object(),
                paid_on=data.get("paid_on"),
                cash_account=cash_account,
                user=request.user,
            )
        except PayrollError as exc:
            return _error(exc)
        return Response(PayrollRunSerializer(run).data)


class PayslipViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Payslips are generated, never posted or edited.

    There is deliberately no `create` and no `update`: accepting a payslip from
    a request is exactly what legacy did, and it is why net pay could be
    anything the browser said.
    """

    queryset = Payslip.objects.select_related("staff", "run", "structure").prefetch_related(
        "lines__component"
    )
    serializer_class = PayslipSerializer
    permission_classes = [HasModulePermission]
    permission_module = "payroll.payslip"
    search_fields = ("number", "staff__first_name", "staff__last_name")
    filterset_fields = ("run", "staff")
    ordering_fields = ("number",)
    permission_action_map = {"detail_view": "view"}

    @extend_schema(responses=None)
    @action(detail=True, methods=["get"], url_path="detail")
    def detail_view(self, request, pk=None):
        """Everything needed to render or print a payslip."""
        return Response(
            stringify_decimals(payroll_service.payslip_detail(self.get_object()))
        )


class LeaveTypeViewSet(AuditedViewSet):
    queryset = LeaveType.objects.all()
    serializer_class = LeaveTypeSerializer
    permission_module = "payroll.leave_type"
    search_fields = ("code", "name")
    filterset_fields = ("is_paid", "is_active")

    def perform_update(self, serializer):
        if "default_days_per_year" not in serializer.validated_data:
            return super().perform_update(serializer)
        new_default = serializer.validated_data["default_days_per_year"]
        with transaction.atomic():
            # Decisions and allocation edits lock staff before the leave type.
            # Use the same order to keep balances stable while validating.
            list(StaffProfile.all_objects.select_for_update().order_by("id").values_list("id", flat=True))
            leave_type = LeaveType.objects.select_for_update().get(pk=serializer.instance.pk)
            approved = (LeaveRequest.objects.filter(leave_type=leave_type, status="approved")
                        .annotate(year=ExtractYear("start_date")).values("staff_id", "year")
                        .annotate(total=Sum("days")))
            overrides = set(LeaveAllocation.objects.filter(leave_type=leave_type).values_list("staff_id", "year"))
            if any(row["total"] > new_default and (row["staff_id"], row["year"]) not in overrides for row in approved):
                raise serializers.ValidationError({"default_days_per_year": "The default cannot be lower than approved leave for an employee without an individual allocation."})
            serializer.instance = leave_type
            serializer.save(updated_by=self.request.user)


class LeaveAllocationViewSet(AuditedViewSet):
    queryset = LeaveAllocation.objects.select_related("staff__user", "leave_type")
    serializer_class = LeaveAllocationSerializer
    permission_module = "payroll.leave_type"
    filterset_fields = ("staff", "leave_type", "year")

    def perform_create(self, serializer):
        data = serializer.validated_data
        with transaction.atomic():
            staff = StaffProfile.objects.select_for_update().get(pk=data["staff"].pk)
            leave_type = LeaveType.objects.select_for_update().get(pk=data["leave_type"].pk)
            if not staff.is_active or not leave_type.is_active:
                raise serializers.ValidationError("Allocations require an active employee and leave type.")
            if LeaveAllocation.objects.filter(staff=staff, leave_type=leave_type, year=data["year"]).exists():
                raise serializers.ValidationError("An allocation already exists for this employee, leave type and year.")
            if data.get("days", Decimal("0")) < leave_service.taken(staff, leave_type, data["year"]):
                raise serializers.ValidationError({"days": "Entitlement cannot be below approved leave."})
            serializer.save(staff=staff, leave_type=leave_type, created_by=self.request.user, updated_by=self.request.user)

    def perform_update(self, serializer):
        existing = serializer.instance
        data = serializer.validated_data
        if any(key in data and data[key] != getattr(existing, key) for key in ("staff", "leave_type", "year")):
            raise serializers.ValidationError("Employee, leave type and year cannot be changed. Create a separate allocation.")
        with transaction.atomic():
            staff = StaffProfile.all_objects.select_for_update().get(pk=existing.staff_id)
            leave_type = LeaveType.objects.select_for_update().get(pk=existing.leave_type_id)
            current = get_object_or_404(LeaveAllocation.objects.select_for_update(), pk=existing.pk)
            days = data.get("days", current.days)
            if days < leave_service.taken(staff, leave_type, current.year):
                raise serializers.ValidationError({"days": "Entitlement cannot be below approved leave."})
            serializer.instance = current
            serializer.save(updated_by=self.request.user)

    def perform_destroy(self, instance):
        with transaction.atomic():
            staff = StaffProfile.all_objects.select_for_update().get(pk=instance.staff_id)
            leave_type = LeaveType.objects.select_for_update().get(pk=instance.leave_type_id)
            current = get_object_or_404(LeaveAllocation.objects.select_for_update(), pk=instance.pk)
            if leave_type.default_days_per_year < leave_service.taken(staff, leave_type, current.year):
                raise serializers.ValidationError("Removing this allocation would put approved leave above the default entitlement.")
            current.delete()


class LeaveRequestViewSet(viewsets.ModelViewSet):
    queryset = LeaveRequest.objects.select_related("staff", "leave_type", "decided_by")
    serializer_class = LeaveRequestSerializer
    permission_classes = [HasModulePermission]
    permission_module = "payroll.leave"
    search_fields = ("staff__employee_id", "staff__user__first_name", "staff__user__last_name", "leave_type__name")
    filterset_fields = ("staff", "leave_type", "status")
    ordering_fields = ("start_date",)
    http_method_names = ["get", "post", "head", "options"]
    permission_action_map = {"decide": "approve", "cancel": "change", "balances": "view"}

    def create(self, request, *args, **kwargs):
        serializer = RequestLeaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        staff = StaffProfile.objects.filter(pk=data["staff"]).first()
        leave_type = LeaveType.objects.filter(pk=data["leave_type"]).first()
        if staff is None or leave_type is None:
            return build_error(
                "not_found",
                "That staff member or leave type does not exist.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        try:
            leave_request = leave_service.request_leave(
                staff=staff,
                leave_type=leave_type,
                start_date=data["start_date"],
                end_date=data["end_date"],
                days=data.get("days"),
                reason=data.get("reason", ""),
                user=request.user,
            )
        except PayrollError as exc:
            return _error(exc)
        return Response(
            LeaveRequestSerializer(leave_request).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=DecideLeaveSerializer, responses=LeaveRequestSerializer)
    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        serializer = DecideLeaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            leave_request = leave_service.decide(
                leave_request=self.get_object(),
                approve=serializer.validated_data["approve"],
                note=serializer.validated_data.get("note", ""),
                user=request.user,
            )
        except PayrollError as exc:
            return _error(exc)
        return Response(LeaveRequestSerializer(leave_request).data)

    @extend_schema(request=None, responses=LeaveRequestSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        try:
            leave_request = leave_service.cancel(
                leave_request=self.get_object(), user=request.user
            )
        except PayrollError as exc:
            return _error(exc)
        return Response(LeaveRequestSerializer(leave_request).data)

    @extend_schema(
        parameters=[
            OpenApiParameter("staff", int, required=True),
            OpenApiParameter("year", int),
        ],
        responses=LeaveBalanceSerializer(many=True),
    )
    @action(detail=False, methods=["get"])
    def balances(self, request):
        from django.utils import timezone

        try:
            staff_id = int(request.query_params.get("staff", ""))
            if not 0 < staff_id <= 9223372036854775807:
                raise ValueError
        except (ValueError, TypeError):
            return build_error("staff_required", "Pass ?staff=<id>.", status_code=status.HTTP_400_BAD_REQUEST)
        staff = StaffProfile.objects.filter(pk=staff_id).first()
        if staff is None:
            return build_error(
                "staff_required",
                "Pass ?staff=<id>.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            year = int(request.query_params.get("year") or timezone.localdate().year)
            if not 1 <= year <= 9999:
                raise ValueError
        except (ValueError, TypeError):
            return build_error("invalid_year", "Pass a valid calendar year.", status_code=status.HTTP_400_BAD_REQUEST)
        return Response(
            stringify_decimals({"staff": staff.pk, "year": year,
                                "results": leave_service.balances(staff, year)})
        )


class PayrollRegisterView(APIView):
    """The whole run on one page — what legacy's payslip list could not show."""

    permission_classes = [HasModulePermission]
    permission_module = "payroll.payslip"
    permission_action_map = {"get": "view"}

    @extend_schema(
        parameters=[
            OpenApiParameter("run", int, required=True),
            OpenApiParameter("export", str),
        ],
        responses=PayslipSerializer(many=True),
    )
    def get(self, request):
        run = PayrollRun.objects.filter(pk=request.query_params.get("run")).first()
        if run is None:
            return build_error(
                "run_required", "Pass ?run=<id>.", status_code=status.HTTP_400_BAD_REQUEST
            )

        payslips = run.payslips.select_related("staff").order_by("staff__employee_id")
        rows = [
            {
                "number": p.number,
                "employee_id": p.staff.employee_id,
                "staff": p.staff.full_name,
                "basic": p.basic,
                "gross_earnings": p.gross_earnings,
                "total_deductions": p.total_deductions,
                "leave_deduction": p.leave_deduction,
                "net_pay": p.net_pay,
            }
            for p in payslips
        ]
        totals = {
            key: sum((row[key] for row in rows), Decimal("0"))
            for key in ("basic", "gross_earnings", "total_deductions",
                        "leave_deduction", "net_pay")
        }

        if request.query_params.get("export") == "csv":
            return _csv_response(
                f"payroll-{run.name}.csv",
                ["Payslip", "Employee ID", "Name", "Basic", "Gross", "Deductions",
                 "Leave", "Net pay"],
                [
                    [r["number"], r["employee_id"], r["staff"], r["basic"],
                     r["gross_earnings"], r["total_deductions"],
                     r["leave_deduction"], r["net_pay"]]
                    for r in rows
                ]
                + [["", "", "TOTAL", totals["basic"], totals["gross_earnings"],
                    totals["total_deductions"], totals["leave_deduction"],
                    totals["net_pay"]]],
            )
        return Response(
            stringify_decimals(
                {"run": run.name, "status": run.status, "rows": rows, "totals": totals}
            )
        )
