import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Discount,
  FeeStructure,
  FeeType,
  Invoice,
  OutstandingRow,
  Payment,
  Statement,
} from "@/types/billing";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const billingService = {
  listFeeTypes: (params?: ListParams) =>
    api.get<Paginated<FeeType>>("/billing/fee-types/", { params }),
  listStructures: (params?: ListParams) =>
    api.get<Paginated<FeeStructure>>("/billing/fee-structures/", { params }),
  listDiscounts: (params?: ListParams) =>
    api.get<Paginated<Discount>>("/billing/discounts/", { params }),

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
