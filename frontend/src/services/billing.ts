import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Discount,
  FeeStructure,
  FeeStructureLine,
  FeeType,
  Invoice,
  OutstandingRow,
  Payment,
  Statement,
} from "@/types/billing";

interface FeeCategory {
  id: number;
  name: string;
  is_active: boolean;
}

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const billingService = {
  listFeeCategories: (params?: ListParams) =>
    api.get<Paginated<FeeCategory>>("/billing/fee-categories/", { params }),
  createFeeCategory: (payload: { name: string }) =>
    api.post<FeeCategory>("/billing/fee-categories/", payload),

  listFeeTypes: (params?: ListParams) =>
    api.get<Paginated<FeeType>>("/billing/fee-types/", { params }),
  createFeeType: (payload: {
    name: string;
    code?: string;
    category?: number | null;
    description?: string;
  }) => api.post<FeeType>("/billing/fee-types/", payload),
  updateFeeType: (id: number, payload: Partial<FeeType>) =>
    api.patch<FeeType>(`/billing/fee-types/${id}/`, payload),

  listStructures: (params?: ListParams) =>
    api.get<Paginated<FeeStructure>>("/billing/fee-structures/", { params }),
  createStructure: (payload: {
    academic_year: number;
    term: number;
    class_level?: number | null;
    name: string;
    description?: string;
  }) => api.post<FeeStructure>("/billing/fee-structures/", payload),
  updateStructure: (id: number, payload: Partial<FeeStructure>) =>
    api.patch<FeeStructure>(`/billing/fee-structures/${id}/`, payload),

  /** One charge in a structure. Money is a string; the frontend never sums it. */
  addStructureLine: (payload: {
    structure: number;
    fee_type: number;
    amount: string;
    due_on?: string | null;
  }) => api.post<FeeStructureLine>("/billing/fee-structure-lines/", payload),
  deleteStructureLine: (id: number) =>
    api.delete<void>(`/billing/fee-structure-lines/${id}/`),

  listDiscounts: (params?: ListParams) =>
    api.get<Paginated<Discount>>("/billing/discounts/", { params }),
  createDiscount: (payload: {
    academic_year: number;
    name: string;
    kind: "fixed" | "percent";
    value: string;
    code?: string;
    description?: string;
  }) => api.post<Discount>("/billing/discounts/", payload),

  listInvoices: (params?: ListParams) =>
    api.get<Paginated<Invoice>>("/billing/invoices/", { params }),
  getInvoice: (id: number) => api.get<Invoice>(`/billing/invoices/${id}/`),
  raiseForClass: (payload: {
    structure: number;
    class_section: number;
    issued_on?: string;
    due_on?: string | null;
  }) =>
    api.post<{ raised: number; skipped: number }>(
      "/billing/invoices/raise-for-class/",
      payload
    ),
  applyDiscount: (id: number, discount: number, note = "") =>
    api.post<Invoice>(`/billing/invoices/${id}/apply-discount/`, {
      discount,
      note,
    }),
  cancelInvoice: (id: number) =>
    api.post<Invoice>(`/billing/invoices/${id}/cancel/`),

  listPayments: (params?: ListParams) =>
    api.get<Paginated<Payment>>("/billing/payments/", { params }),
  receivePayment: (payload: Record<string, unknown>) =>
    api.post<Payment>("/billing/payments/", payload),
  receipt: (id: number) =>
    api.get<Record<string, unknown>>(`/billing/payments/${id}/receipt/`),

  statement: (learner: number, params?: ListParams) =>
    api.get<Statement>("/billing/statement/", { params: { learner, ...params } }),

  outstanding: (params?: ListParams) =>
    api.get<OutstandingRow[]>("/billing/outstanding/", { params }),

  /** `export=csv`, not `format=csv` — DRF reserves `format`. */
  outstandingCsvUrl: (params?: ListParams) => {
    const url = new URL(`${API_BASE_URL}/billing/outstanding/`);
    for (const [key, value] of Object.entries(params ?? {})) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
    url.searchParams.set("export", "csv");
    return url.toString();
  },
};
