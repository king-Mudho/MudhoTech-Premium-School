import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  GenerateResult,
  LeaveBalance,
  LeaveAllocation,
  LeaveRequest,
  LeaveType,
  PayrollRegister,
  PayrollRun,
  Payslip,
  SalaryComponent,
  SalaryStructure,
} from "@/types/payroll";

type ListParams = Record<string, string | number | boolean | undefined | null>;

/** `export=csv`, not `format=csv` — DRF reserves `format`. */
function csvUrl(path: string, params?: ListParams) {
  const url = new URL(`${API_BASE_URL}${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  }
  url.searchParams.set("export", "csv");
  return url.toString();
}

export const payrollService = {
  listComponents: (params?: ListParams) =>
    api.get<Paginated<SalaryComponent>>("/payroll/components/", { params }),
  createComponent: (payload: Partial<SalaryComponent>) =>
    api.post<SalaryComponent>("/payroll/components/", payload),

  listStructures: (params?: ListParams) =>
    api.get<Paginated<SalaryStructure>>("/payroll/structures/", { params }),
  createStructure: (payload: Partial<SalaryStructure>) =>
    api.post<SalaryStructure>("/payroll/structures/", payload),

  listRuns: (params?: ListParams) =>
    api.get<Paginated<PayrollRun>>("/payroll/runs/", { params }),
  createRun: (payload: {
    period_start: string;
    period_end: string;
    name?: string;
    note?: string;
  }) => api.post<PayrollRun>("/payroll/runs/", payload),
  /**
   * Compute payslips. Nothing is sent but *who* — every figure is derived
   * server-side from the salary structure in force.
   */
  generate: (id: number, staff?: number[]) =>
    api.post<GenerateResult>(
      `/payroll/runs/${id}/generate/`,
      staff ? { staff } : {}
    ),
  /** Posts the cost to the ledger. An `approve` action, and a finance one. */
  approve: (id: number) => api.post<PayrollRun>(`/payroll/runs/${id}/approve/`),
  pay: (id: number, paidOn?: string) =>
    api.post<PayrollRun>(`/payroll/runs/${id}/pay/`, paidOn ? { paid_on: paidOn } : {}),

  listPayslips: (params?: ListParams) =>
    api.get<Paginated<Payslip>>("/payroll/payslips/", { params }),
  payslipDetail: (id: number) =>
    api.get<Record<string, unknown>>(`/payroll/payslips/${id}/detail/`),

  register: (run: number) =>
    api.get<PayrollRegister>("/payroll/register/", { params: { run } }),
  registerCsvUrl: (run: number) => csvUrl("/payroll/register/", { run }),

  listLeaveTypes: (params?: ListParams) =>
    api.get<Paginated<LeaveType>>("/payroll/leave-types/", { params }),
  createLeaveType: (payload: { code: string; name: string; is_paid: boolean; default_days_per_year: string }) =>
    api.post<LeaveType>("/payroll/leave-types/", payload),
  listLeaveAllocations: (params?: ListParams) =>
    api.get<Paginated<LeaveAllocation>>("/payroll/leave-allocations/", { params }),
  createLeaveAllocation: (payload: { staff: number; leave_type: number; year: number; days: string }) =>
    api.post<LeaveAllocation>("/payroll/leave-allocations/", payload),
  updateLeaveAllocation: (id: number, days: string) =>
    api.patch<LeaveAllocation>(`/payroll/leave-allocations/${id}/`, { days }),
  listLeaveRequests: (params?: ListParams) =>
    api.get<Paginated<LeaveRequest>>("/payroll/leave-requests/", { params }),
  requestLeave: (payload: {
    staff: number;
    leave_type: number;
    start_date: string;
    end_date: string;
    days?: string;
    reason?: string;
  }) => api.post<LeaveRequest>("/payroll/leave-requests/", payload),
  decideLeave: (id: number, approve: boolean, note = "") =>
    api.post<LeaveRequest>(`/payroll/leave-requests/${id}/decide/`, {
      approve,
      note,
    }),
  cancelLeave: (id: number) =>
    api.post<LeaveRequest>(`/payroll/leave-requests/${id}/cancel/`),
  leaveBalances: (staff: number, year?: number) =>
    api.get<{ staff: number; year: number; results: LeaveBalance[] }>(
      "/payroll/leave-requests/balances/",
      { params: { staff, year } }
    ),
};
