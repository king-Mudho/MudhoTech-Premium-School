import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Asset,
  AssetCategory,
  AssetDisposal,
  AssetRegister,
  DepreciationMethod,
  DepreciationRun,
  RunPreview,
} from "@/types/fixedassets";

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

export const fixedAssetsService = {
  listMethods: (params?: ListParams) =>
    api.get<Paginated<DepreciationMethod>>("/fixed-assets/methods/", { params }),
  createMethod: (payload: Partial<DepreciationMethod>) =>
    api.post<DepreciationMethod>("/fixed-assets/methods/", payload),

  listCategories: (params?: ListParams) =>
    api.get<Paginated<AssetCategory>>("/fixed-assets/categories/", { params }),
  createCategory: (payload: Partial<AssetCategory>) =>
    api.post<AssetCategory>("/fixed-assets/categories/", payload),
  updateCategory: (id: number, payload: Partial<AssetCategory>) =>
    api.patch<AssetCategory>(`/fixed-assets/categories/${id}/`, payload),

  listAssets: (params?: ListParams) =>
    api.get<Paginated<Asset>>("/fixed-assets/assets/", { params }),
  getAsset: (id: number) => api.get<Asset>(`/fixed-assets/assets/${id}/`),
  registerAsset: (payload: Record<string, unknown>) =>
    api.post<Asset>("/fixed-assets/assets/", payload),
  disposeAsset: (
    id: number,
    payload: { kind: string; disposal_date: string; proceeds?: string; note?: string }
  ) => api.post<AssetDisposal>(`/fixed-assets/assets/${id}/dispose/`, payload),
  transferAsset: (
    id: number,
    payload: { department?: number; custodian?: number; location?: string }
  ) => api.post<Asset>(`/fixed-assets/assets/${id}/transfer/`, payload),

  listDisposals: (params?: ListParams) =>
    api.get<Paginated<AssetDisposal>>("/fixed-assets/disposals/", { params }),

  listRuns: (params?: ListParams) =>
    api.get<Paginated<DepreciationRun>>("/fixed-assets/runs/", { params }),
  /** What a run would charge, without writing anything. */
  previewRun: (periodStart: string, periodEnd: string) =>
    api.get<RunPreview>("/fixed-assets/runs/preview/", {
      params: { period_start: periodStart, period_end: periodEnd },
    }),
  createRun: (payload: {
    period_start: string;
    period_end: string;
    note?: string;
    units?: Record<string, string>;
  }) => api.post<DepreciationRun>("/fixed-assets/runs/", payload),
  /** Posts to the General Ledger. An `approve` action. */
  postRun: (id: number) =>
    api.post<DepreciationRun>(`/fixed-assets/runs/${id}/post/`),
  deleteRun: (id: number) => api.delete(`/fixed-assets/runs/${id}/`),

  register: (params?: ListParams) =>
    api.get<AssetRegister>("/fixed-assets/register/", { params }),
  registerCsvUrl: (params?: ListParams) => csvUrl("/fixed-assets/register/", params),

  schedule: (asset: number) =>
    api.get<Record<string, unknown>>("/fixed-assets/schedule/", {
      params: { asset },
    }),
  scheduleCsvUrl: (asset: number) => csvUrl("/fixed-assets/schedule/", { asset }),
};
