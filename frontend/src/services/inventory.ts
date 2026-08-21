import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Item,
  ItemCategory,
  ItemIssue,
  MovementLedger,
  OutstandingIssues,
  StockMovement,
  StockReport,
  Store,
} from "@/types/inventory";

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

export const inventoryService = {
  listCategories: (params?: ListParams) =>
    api.get<Paginated<ItemCategory>>("/inventory/categories/", { params }),
  listStores: (params?: ListParams) =>
    api.get<Paginated<Store>>("/inventory/stores/", { params }),

  listItems: (params?: ListParams) =>
    api.get<Paginated<Item>>("/inventory/items/", { params }),
  createItem: (payload: Partial<Item>) => api.post<Item>("/inventory/items/", payload),
  updateItem: (id: number, payload: Partial<Item>) =>
    api.patch<Item>(`/inventory/items/${id}/`, payload),

  listMovements: (params?: ListParams) =>
    api.get<Paginated<StockMovement>>("/inventory/movements/", { params }),
  /** Each movement is created by the action that caused it. */
  receive: (payload: Record<string, unknown>) =>
    api.post<StockMovement>("/inventory/movements/receive/", payload),
  /** An `approve` action — it overrides the counted figure. */
  adjust: (payload: {
    item: number;
    store: number;
    quantity: number;
    increase: boolean;
    reason: string;
    moved_on?: string;
  }) => api.post<StockMovement>("/inventory/movements/adjust/", payload),
  transfer: (payload: {
    item: number;
    from_store: number;
    to_store: number;
    quantity: number;
    note?: string;
  }) =>
    api.post<{ out: StockMovement; in: StockMovement }>(
      "/inventory/movements/transfer/",
      payload
    ),

  listIssues: (params?: ListParams) =>
    api.get<Paginated<ItemIssue>>("/inventory/issues/", { params }),
  issue: (payload: {
    item: number;
    store: number;
    issued_to: number;
    quantity: number;
    issued_on?: string;
    due_on?: string;
    note?: string;
  }) => api.post<ItemIssue>("/inventory/issues/", payload),
  /** Writes `returned_on`; `due_on` is untouched. */
  returnItem: (
    id: number,
    payload: { quantity?: number; returned_on?: string; note?: string } = {}
  ) => api.post<ItemIssue>(`/inventory/issues/${id}/return/`, payload),

  stock: (params?: ListParams) =>
    api.get<StockReport>("/inventory/stock/", { params }),
  stockCsvUrl: (params?: ListParams) => csvUrl("/inventory/stock/", params),

  ledger: (item: number, params?: ListParams) =>
    api.get<MovementLedger>("/inventory/ledger/", { params: { item, ...params } }),
  ledgerCsvUrl: (item: number, params?: ListParams) =>
    csvUrl("/inventory/ledger/", { item, ...params }),

  outstanding: (params?: ListParams) =>
    api.get<OutstandingIssues>("/inventory/outstanding/", { params }),
  outstandingCsvUrl: (params?: ListParams) =>
    csvUrl("/inventory/outstanding/", params),
};
