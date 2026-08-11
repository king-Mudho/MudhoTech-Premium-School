import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  LinePreview,
  Outstanding,
  Partner,
  PartnerInvoice,
  PartnerSettlement,
  PartnerStatement,
} from "@/types/partners";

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

export const partnersService = {
  listPartners: (params?: ListParams) =>
    api.get<Paginated<Partner>>("/partners/partners/", { params }),
  createPartner: (payload: Partial<Partner>) =>
    api.post<Partner>("/partners/partners/", payload),
  updatePartner: (id: number, payload: Partial<Partner>) =>
    api.patch<Partner>(`/partners/partners/${id}/`, payload),

  statement: (id: number, params?: ListParams) =>
    api.get<PartnerStatement>(`/partners/partners/${id}/statement/`, { params }),
  statementCsvUrl: (id: number, params?: ListParams) =>
    csvUrl(`/partners/partners/${id}/statement/`, params),

  listInvoices: (params?: ListParams) =>
    api.get<Paginated<PartnerInvoice>>("/partners/invoices/", { params }),
  getInvoice: (id: number) =>
    api.get<PartnerInvoice>(`/partners/invoices/${id}/`),
  /** Header and lines in one request. */
  createInvoice: (payload: Record<string, unknown>) =>
    api.post<PartnerInvoice>("/partners/invoices/", payload),
  issueInvoice: (id: number) =>
    api.post<PartnerInvoice>(`/partners/invoices/${id}/issue/`),
  cancelInvoice: (id: number) =>
    api.post<PartnerInvoice>(`/partners/invoices/${id}/cancel/`),

  /**
   * The line total, computed server-side. The browser never derives it —
   * legacy did that arithmetic in PHP twice and got it wrong both times.
   */
  linePreview: (payload: {
    quantity: string;
    unit_price: string;
    discount_percent?: string;
  }) => api.post<LinePreview>("/partners/line-preview/", payload),

  listSettlements: (params?: ListParams) =>
    api.get<Paginated<PartnerSettlement>>("/partners/settlements/", { params }),
  settle: (payload: Record<string, unknown>) =>
    api.post<PartnerSettlement>("/partners/settlements/", payload),
  advice: (id: number) =>
    api.get<Record<string, unknown>>(`/partners/settlements/${id}/advice/`),

  outstanding: (params?: ListParams) =>
    api.get<Outstanding>("/partners/outstanding/", { params }),
  outstandingCsvUrl: (params?: ListParams) =>
    csvUrl("/partners/outstanding/", params),
};
