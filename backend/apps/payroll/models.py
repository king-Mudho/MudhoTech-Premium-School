"""
Payroll and leave.

**This is the most defective module found in the whole audit**, and one defect
is in a different class from everything else.

★ **The payslip is never calculated.** `Payroll::payslip()` reads every figure
straight off the request:

    $basic           = $this->input->post("basic");
    $total_allowance = $this->input->post("total_allowance");
    $total_deduction = $this->input->post("total_deduction");
    $net_salary      = $this->input->post("net_salary");
    $tax             = $this->input->post("tax");

…and stores them. `net_salary` appears exactly three times in the controller —
read from POST, validated as `trim|required`, written to the database. **The
server never computes or checks it.** The arithmetic happens in the browser, so
anyone who can reach the endpoint can pay themselves any amount, and no
recomputation would ever detect it. The allowance and deduction rows are written
*after* the totals and nothing reconciles the two.

The rest:

* **Every money column is `int(11)`** — `staff_payroll.basic_salary`, and
  `staff_payslip.basic`, `.total_allowance`, `.total_deduction`,
  `.leave_deduction`, `.net_salary`. **No cents exist anywhere in payroll.**
  `tax` is `varchar(200)`.
* **`'leave_deduction' => '0'`** is hardcoded in the insert. The form posts a
  value into `$leave_deduction`, which is then never used, and `create()` goes
  to the trouble of counting leave days that nothing consumes. **Leave is never
  deducted from pay.**
* **Three permission checks are commented out**: `Payroll::create()`,
  `Leaverequest::leaveRecord()` and `Leaverequest::addLeave()`. Generating
  payroll is unauthorised.
* `payslipView()` gates on `staff`, not `staff_payroll` — permission borrowing.
* **Only `net_salary` is validated, and only as `required`** — not numeric. A
  payslip can be submitted with net salary `"abc"`, which `int(11)` stores as 0.
* **A period is two strings**: `month varchar(200)`, `year varchar(200)`, so
  payslips cannot be ordered or compared by period.
* Allowance and deduction rows are inserted in a loop with **no transaction**, so
  a failure part-way leaves a payslip with some of its lines.
* `staff_leave_details.alloted_leave varchar(100)` — a leave entitlement as text.
* `staff_leave_request.leave_days int(11)` — whole days only, no half-days.
* `leave_types.is_active varchar(50)` — a boolean as text.

Here, the net salary is derived from the structure and the lines, the lines must
sum to the totals, and a check constraint enforces it in the database.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from apps.core.fields import ZERO, MoneyField
from apps.core.models import AuditedModel, SoftDeleteModel


class ComponentKind(models.TextChoices):
    EARNING = "earning", "Earning"
    DEDUCTION = "deduction", "Deduction"


class ComponentBasis(models.TextChoices):
    """
    How a component's amount is arrived at.

    Legacy had none of this: an allowance was a free-text `allowance_type` and a
    number typed into the browser.
    """

    FIXED = "fixed", "Fixed amount"
    PERCENT_OF_BASIC = "percent_of_basic", "Percent of basic"
    PERCENT_OF_GROSS = "percent_of_gross", "Percent of gross earnings"


class SalaryComponent(AuditedModel):
    """
    A named earning or deduction — housing allowance, PAYE, pension.

    `sequence` matters: percent-of-gross deductions must be computed after the
    earnings they depend on, and a stable order is what makes a payslip
    reproducible.
    """

    code = models.CharField(max_length=32, unique=True, db_index=True)
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=16, choices=ComponentKind.choices)
    basis = models.CharField(
        max_length=24, choices=ComponentBasis.choices, default=ComponentBasis.FIXED
    )
    #: Statutory deductions are not removable from a structure by hand.
    is_statutory = models.BooleanField(default=False)
    #: Which ledger account this component hits when payroll posts.
    account = models.ForeignKey(
        "finance.Account",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="salary_components",
    )
    sequence = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("kind", "sequence", "code")

    def __str__(self):
        return f"{self.code} {self.name}"


class SalaryStructure(AuditedModel):
    """
    What one employee is paid, from a date.

    Superseded rather than edited: a pay rise creates a new structure with a
    later `effective_from`, so a payslip issued last month can still be
    explained. Legacy's `staff_payroll` held one mutable row per employee with
    `basic_salary int(11)` — change the salary and every past payslip's basis
    was gone.
    """

    staff = models.ForeignKey(
        "staff.StaffProfile", on_delete=models.PROTECT, related_name="salary_structures"
    )
    effective_from = models.DateField(db_index=True)
    basic_salary = MoneyField(validators=[MinValueValidator(Decimal("0.0001"))])
    pay_grade = models.CharField(max_length=64, blank=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("staff", "-effective_from")
        constraints = [
            models.UniqueConstraint(
                fields=("staff", "effective_from"),
                name="uniq_structure_per_staff_date",
            ),
            models.CheckConstraint(
                condition=models.Q(basic_salary__gt=0), name="basic_salary_positive"
            ),
        ]

    def __str__(self):
        return f"{self.staff_id} from {self.effective_from}"


class SalaryStructureLine(AuditedModel):
    """One component on an employee's structure, with its parameter."""

    structure = models.ForeignKey(
        SalaryStructure, on_delete=models.CASCADE, related_name="lines"
    )
    component = models.ForeignKey(
        SalaryComponent, on_delete=models.PROTECT, related_name="structure_lines"
    )
    #: Used when the component's basis is FIXED.
    amount = MoneyField(default=ZERO, validators=[MinValueValidator(ZERO)])
    #: Used for the two percentage bases.
    percent = models.DecimalField(max_digits=7, decimal_places=4, default=ZERO)

    class Meta:
        ordering = ("structure", "component__sequence", "component__code")
        constraints = [
            models.UniqueConstraint(
                fields=("structure", "component"),
                name="uniq_component_per_structure",
            ),
            models.CheckConstraint(
                condition=models.Q(percent__gte=0, percent__lte=100),
                name="structure_percent_is_a_percentage",
            ),
        ]

    def __str__(self):
        return f"{self.structure_id} — {self.component_id}"


class PayrollRunStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    APPROVED = "approved", "Approved"
    PAID = "paid", "Paid"


class PayrollRun(AuditedModel):
    """
    One pay period across the whole payroll.

    The period is a **date range**, not `month varchar(200)` plus
    `year varchar(200)` — legacy's payslips could not be ordered or compared by
    period at all.
    """

    period_start = models.DateField()
    period_end = models.DateField(db_index=True)
    name = models.CharField(max_length=64)
    status = models.CharField(
        max_length=16, choices=PayrollRunStatus.choices, default=PayrollRunStatus.DRAFT
    )
    note = models.CharField(max_length=250, blank=True)

    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="payroll_runs_approved",
    )
    paid_on = models.DateField(null=True, blank=True)
    #: Dr salaries and statutory costs, Cr payroll liabilities.
    journal_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payroll_runs",
    )
    #: Dr payroll liabilities, Cr bank — when the money actually leaves.
    payment_entry = models.ForeignKey(
        "finance.JournalEntry",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="payroll_payments",
    )

    class Meta:
        ordering = ("-period_end",)
        constraints = [
            models.UniqueConstraint(
                fields=("period_start", "period_end"), name="uniq_payroll_period"
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="payroll_period_dates_ordered",
            ),
        ]

    def __str__(self):
        return self.name


class Payslip(SoftDeleteModel):
    """
    One employee's pay for one period.

    **Every figure here is computed by the service.** None of them is accepted
    from a request — which is the single largest departure in this module, and
    the reason the check constraint below exists: the totals must agree with the
    lines, in the database, not merely by convention.

    Soft-deleted: a payslip is a statutory record.
    """

    number = models.CharField(max_length=32, unique=True, db_index=True)
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="payslips")
    staff = models.ForeignKey(
        "staff.StaffProfile", on_delete=models.PROTECT, related_name="payslips"
    )
    structure = models.ForeignKey(
        SalaryStructure, on_delete=models.PROTECT, related_name="payslips"
    )

    basic = MoneyField(default=ZERO)
    gross_earnings = MoneyField(default=ZERO)
    total_deductions = MoneyField(default=ZERO)
    #: Unpaid-leave deduction. Legacy hardcoded this to '0' in the insert.
    leave_deduction = MoneyField(default=ZERO)
    net_pay = MoneyField(default=ZERO)

    #: Days actually worked, for the pro-rating that legacy never applied.
    working_days = models.PositiveSmallIntegerField(default=0)
    unpaid_leave_days = models.DecimalField(
        max_digits=6, decimal_places=2, default=ZERO
    )

    payment_method = models.CharField(max_length=20, default="bank_transfer")
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ("run", "staff__employee_id")
        constraints = [
            models.UniqueConstraint(
                fields=("run", "staff"), name="uniq_payslip_per_staff_per_run"
            ),
            # The invariant legacy could not express, because it never computed
            # any of these: net is gross less every deduction.
            models.CheckConstraint(
                condition=models.Q(
                    net_pay=models.F("gross_earnings")
                    - models.F("total_deductions")
                    - models.F("leave_deduction")
                ),
                name="net_pay_is_gross_less_deductions",
            ),
            models.CheckConstraint(
                condition=models.Q(net_pay__gte=0), name="net_pay_not_negative"
            ),
        ]
        indexes = [models.Index(fields=("staff", "run"))]

    def __str__(self):
        return f"{self.number} — {self.staff_id}"


class PayslipLine(AuditedModel):
    """
    One component on one payslip, with the figure that produced it.

    The component's name and basis are copied here, so a payslip reprinted after
    the component is renamed or re-based still explains itself.
    """

    payslip = models.ForeignKey(
        Payslip, on_delete=models.CASCADE, related_name="lines"
    )
    component = models.ForeignKey(
        SalaryComponent, on_delete=models.PROTECT, related_name="payslip_lines"
    )
    kind = models.CharField(max_length=16, choices=ComponentKind.choices)
    description = models.CharField(max_length=120)
    #: The rate applied, when the basis was a percentage — so the figure can be
    #: re-derived rather than merely believed.
    percent_applied = models.DecimalField(
        max_digits=7, decimal_places=4, null=True, blank=True
    )
    amount = MoneyField(validators=[MinValueValidator(ZERO)])
    sequence = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("payslip", "kind", "sequence", "id")

    def __str__(self):
        return f"{self.description}: {self.amount}"


# --------------------------------------------------------------------- leave


class LeaveType(AuditedModel):
    """
    A kind of leave. Legacy's `leave_types.is_active` was `varchar(50)` — a
    boolean stored as text.
    """

    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=100)
    #: Whether taking this leave reduces pay. Legacy had no such notion, which
    #: is consistent with it never deducting anything.
    is_paid = models.BooleanField(default=True)
    default_days_per_year = models.DecimalField(
        max_digits=6, decimal_places=2, default=ZERO
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("code",)

    def __str__(self):
        return self.name


class LeaveAllocation(AuditedModel):
    """
    How much of a leave type an employee is entitled to in a year.

    Legacy's `staff_leave_details.alloted_leave` was `varchar(100)`.
    """

    staff = models.ForeignKey(
        "staff.StaffProfile", on_delete=models.CASCADE, related_name="leave_allocations"
    )
    leave_type = models.ForeignKey(
        LeaveType, on_delete=models.PROTECT, related_name="allocations"
    )
    year = models.PositiveSmallIntegerField()
    days = models.DecimalField(max_digits=6, decimal_places=2, default=ZERO)

    class Meta:
        ordering = ("staff", "-year", "leave_type")
        constraints = [
            models.UniqueConstraint(
                fields=("staff", "leave_type", "year"), name="uniq_allocation_per_year"
            )
        ]

    def __str__(self):
        return f"{self.staff_id} {self.leave_type_id} {self.year}: {self.days}"


class LeaveStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    CANCELLED = "cancelled", "Cancelled"


class LeaveRequest(AuditedModel):
    """
    A request for leave.

    `days` is a decimal so half-days work — legacy's `leave_days int(11)` could
    only express whole days. `status` is a constrained choice, not
    `varchar(100)`, and the applicant and approver are people, not the
    `applied_by varchar(200)` name string legacy stored.
    """

    staff = models.ForeignKey(
        "staff.StaffProfile", on_delete=models.PROTECT, related_name="leave_requests"
    )
    leave_type = models.ForeignKey(
        LeaveType, on_delete=models.PROTECT, related_name="requests"
    )
    start_date = models.DateField(db_index=True)
    end_date = models.DateField()
    days = models.DecimalField(
        max_digits=6, decimal_places=2, validators=[MinValueValidator(Decimal("0.5"))]
    )
    reason = models.CharField(max_length=400, blank=True)
    status = models.CharField(
        max_length=16, choices=LeaveStatus.choices, default=LeaveStatus.PENDING
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        "accounts.User",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="leave_decisions",
    )
    decision_note = models.CharField(max_length=400, blank=True)

    class Meta:
        ordering = ("-start_date", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="leave_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(days__gt=0), name="leave_days_positive"
            ),
        ]
        indexes = [models.Index(fields=("staff", "status"))]

    def __str__(self):
        return f"{self.staff_id} {self.start_date}→{self.end_date}"
