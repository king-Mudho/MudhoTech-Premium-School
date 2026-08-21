import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  UniformPayment,
  UniformProduct,
  UniformSale,
  UniformSaleLine,
  UniformSalesReport,
  UniformStatement,
  UniformStockReport,
  UniformVariant,
} from "@/types/uniforms";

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

export const uniformsService = {
  listProducts: (params?: ListParams) =>
    api.get<Paginated<UniformProduct>>("/uniforms/products/", { params }),
  createProduct: (payload: Partial<UniformProduct>) =>
    api.post<UniformProduct>("/uniforms/products/", payload),

  listVariants: (params?: ListParams) =>
    api.get<Paginated<UniformVariant>>("/uniforms/variants/", { params }),
  /** Creating a variant also creates the stock item behind it. */
  createVariant: (payload: {
    product: number;
    size?: string;
    colour?: string;
    style?: string;
    gender?: string;
    selling_price: string;
    unit_cost?: string;
    reorder_level?: number;
  }) => api.post<UniformVariant>("/uniforms/variants/", payload),
  /** Past sales keep the price they were charged at. */
  setPricing: (
    id: number,
    payload: { selling_price?: string; unit_cost?: string }
  ) => api.post<UniformVariant>(`/uniforms/variants/${id}/pricing/`, payload),

  listSales: (params?: ListParams) =>
    api.get<Paginated<UniformSale>>("/uniforms/sales/", { params }),
  getSale: (id: number) => api.get<UniformSale>(`/uniforms/sales/${id}/`),
  /** Opens a draft owned by whoever started it. */
  startSale: (payload: {
    store: number;
    learner?: number;
    customer_name?: string;
    sold_on?: string;
  }) => api.post<UniformSale>("/uniforms/sales/", payload),
  addLine: (
    id: number,
    payload: { variant: number; quantity: number; discount_amount?: string }
  ) => api.post<UniformSale>(`/uniforms/sales/${id}/lines/`, payload),
  removeLine: (id: number, lineId: number) =>
    api.delete<UniformSale>(`/uniforms/sales/${id}/lines/${lineId}/`),
  /** Takes the money, moves the stock and posts the ledger in one transaction. */
  completeSale: (
    id: number,
    payload: {
      amount_tendered?: string;
      payment_method?: string;
      on_account?: boolean;
    }
  ) => api.post<UniformSale>(`/uniforms/sales/${id}/complete/`, payload),
  /** An `approve` action — it reverses a ledger posting. */
  voidSale: (id: number, payload: { reason?: string } = {}) =>
    api.post<UniformSale>(`/uniforms/sales/${id}/void/`, payload),
  discardDraft: (id: number) => api.delete<void>(`/uniforms/sales/${id}/`),
  saleLines: (id: number) =>
    api.get<UniformSaleLine[]>(`/uniforms/sales/${id}/line-list/`),

  listPayments: (params?: ListParams) =>
    api.get<Paginated<UniformPayment>>("/uniforms/payments/", { params }),
  receivePayment: (payload: {
    learner: number;
    amount: string;
    received_on?: string;
    method?: string;
    reference?: string;
    note?: string;
    allocations?: { sale: number; amount: string }[];
  }) => api.post<UniformPayment>("/uniforms/payments/", payload),

  stock: (params?: ListParams) =>
    api.get<UniformStockReport>("/uniforms/stock/", { params }),
  stockCsvUrl: (params?: ListParams) => csvUrl("/uniforms/stock/", params),

  statement: (learner: number, params?: ListParams) =>
    api.get<UniformStatement>("/uniforms/statement/", {
      params: { learner, ...params },
    }),
  statementCsvUrl: (learner: number, params?: ListParams) =>
    csvUrl("/uniforms/statement/", { learner, ...params }),

  salesReport: (params?: ListParams) =>
    api.get<UniformSalesReport>("/uniforms/sales-report/", { params }),
  salesReportCsvUrl: (params?: ListParams) =>
    csvUrl("/uniforms/sales-report/", params),
};
