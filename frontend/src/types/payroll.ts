/**
 * Payroll and leave.
 *
 * Every figure on a payslip is computed by the server and read-only here. The
 * browser does not calculate pay — legacy did exactly that, which is why its
 * net salary was whatever the form posted.
 */
import type { Money } from "./billing";

export type { Money };

export type ComponentKind = "earning" | "deduction";

export type ComponentBasis =
  | "fixed"
  | "percent_of_basic"
  | "percent_of_gross";

export interface SalaryComponent {
  id: number;
  code: string;
  name: string;
  kind: ComponentKind;
  basis: ComponentBasis;
  is_statutory: boolean;
  account: number | null;
  sequence: number;
  is_active: boolean;
}

export interface SalaryStructureLine {
  id: number;
  structure: number;
  component: number;
  component_code: string;
  component_name: string;
  component_kind: ComponentKind;
  component_basis: ComponentBasis;
  amount: Money;
  percent: string;
}

export interface SalaryStructure {
  id: number;
  staff: number;
  staff_name: string;
  effective_from: string;
  basic_salary: Money;
  pay_grade: string;
  note: string;
  lines: SalaryStructureLine[];
}

export type PayrollRunStatus = "draft" | "approved" | "paid";

export interface PayrollRun {
  id: number;
  name: string;
  period_start: string;
  period_end: string;
  status: PayrollRunStatus;
  note: string;
  approved_at: string | null;
  paid_on: string | null;
  journal_entry: number | null;
  journal_entry_number: string | null;
  payment_entry: number | null;
  payslip_count: number;
  total_net: Money;
}

export interface PayslipLine {
  id: number;
  component: number;
  kind: ComponentKind;
  description: string;
  /** The rate applied, so the figure can be re-derived. */
  percent_applied: string | null;
  amount: Money;
}

export interface Payslip {
  id: number;
  number: string;
  run: number;
  period: string;
  run_status: PayrollRunStatus;
  staff: number;
  staff_name: string;
  employee_id: string;
  structure: number;
  basic: Money;
  gross_earnings: Money;
  total_deductions: Money;
  leave_deduction: Money;
  net_pay: Money;
  working_days: number;
  unpaid_leave_days: string;
  payment_method: string;
  reference: string;
  note: string;
  lines: PayslipLine[];
}

export interface PayrollRegisterRow {
  number: string;
  employee_id: string;
  staff: string;
  basic: Money;
  gross_earnings: Money;
  total_deductions: Money;
  leave_deduction: Money;
  net_pay: Money;
}

export interface PayrollRegister {
  run: string;
  status: PayrollRunStatus;
  rows: PayrollRegisterRow[];
  totals: Record<string, Money>;
}

export interface GenerateResult {
  generated: string[];
  /** Who was left out, and why — never a silent skip. */
  skipped: { staff: number; name: string; reason: string }[];
}

export interface LeaveType {
  id: number;
  code: string;
  name: string;
  is_paid: boolean;
  default_days_per_year: string;
  is_active: boolean;
}

export interface LeaveAllocation {
  id: number;
  staff: number;
  staff_name: string;
  leave_type: number;
  year: number;
  days: string;
}

export type LeaveStatus = "pending" | "approved" | "rejected" | "cancelled";

export interface LeaveRequest {
  id: number;
  staff: number;
  staff_name: string;
  leave_type: number;
  leave_type_name: string;
  start_date: string;
  end_date: string;
  days: string;
  reason: string;
  status: LeaveStatus;
  decided_at: string | null;
  decided_by: number | null;
  decided_by_name: string | null;
  decision_note: string;
}

export interface LeaveBalance {
  leave_type: string;
  name: string;
  is_paid: boolean;
  entitlement: string;
  taken: string;
  remaining: string;
}

export const COMPONENT_KIND_LABEL: Record<ComponentKind, string> = {
  earning: "Earning",
  deduction: "Deduction",
};

export const COMPONENT_BASIS_LABEL: Record<ComponentBasis, string> = {
  fixed: "Fixed amount",
  percent_of_basic: "Percent of basic",
  percent_of_gross: "Percent of gross",
};

export const RUN_STATUS_LABEL: Record<PayrollRunStatus, string> = {
  draft: "Draft",
  approved: "Approved",
  paid: "Paid",
};

export const LEAVE_STATUS_LABEL: Record<LeaveStatus, string> = {
  pending: "Pending",
  approved: "Approved",
  rejected: "Rejected",
  cancelled: "Cancelled",
};

export const SKIP_REASON_LABEL: Record<string, string> = {
  no_salary_structure: "No salary structure in force",
  net_pay_negative: "Deductions exceed gross pay",
  payslip_exists: "Already has a payslip",
};
