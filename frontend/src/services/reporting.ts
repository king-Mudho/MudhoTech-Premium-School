import { API_BASE_URL, api } from "./client";
import type {
  AssetGrouping,
  AssetListing,
  CashFlowStatement,
  ImpairmentReport,
  ReportEntry,
  ReportGroup,
  StatementPack,
} from "@/types/reporting";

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

export const reportingService = {
  /**
   * ★ Every report the caller may actually open, with the path the server
   * resolved from the route itself — so a menu entry cannot outlive its
   * endpoint.
   */
  catalogue: () => api.get<ReportGroup[]>("/reports/"),
  catalogueGroup: (group: string) =>
    api.get<ReportEntry[]>("/reports/", { params: { group } }),

  cashFlow: (params: { date_from: string; date_to: string }) =>
    api.get<CashFlowStatement>("/reports/cash-flow/", { params }),
  cashFlowCsvUrl: (params: { date_from: string; date_to: string }) =>
    csvUrl("/reports/cash-flow/", params),

  statements: (params: { date_from: string; date_to: string }) =>
    api.get<StatementPack>("/reports/statements/", { params }),

  assetListing: (params?: { group_by?: AssetGrouping; status?: string }) =>
    api.get<AssetListing>("/reports/asset-listings/", { params }),
  assetListingCsvUrl: (params?: ListParams) =>
    csvUrl("/reports/asset-listings/", params),

  impairments: (params?: { date_from?: string; date_to?: string }) =>
    api.get<ImpairmentReport>("/reports/asset-impairments/", { params }),
  impairmentsCsvUrl: (params?: ListParams) =>
    csvUrl("/reports/asset-impairments/", params),
  /** Writing an asset down. Needs `approve` on `fixedassets.asset`. */
  impair: (payload: {
    asset: number;
    recoverable_amount: string;
    reason: string;
    impairment_date?: string;
  }) => api.post<{ id: number; loss: string }>("/reports/asset-impairments/", payload),
};
