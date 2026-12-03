import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  EvaluationEntry,
  EvaluationSheetRow,
  Homework,
  HomeworkReportRow,
} from "@/types/homework";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const homeworkService = {
  list: (params?: ListParams) =>
    api.get<Paginated<Homework>>("/homework/homework/", { params }),
  get: (id: number) => api.get<Homework>(`/homework/homework/${id}/`),
  assign: (payload: Record<string, unknown> | FormData) =>
    api.post<Homework>("/homework/homework/", payload),
  attachmentUrl: (id: number) => `${API_BASE_URL}/homework/homework/${id}/attachment/`,
  update: (id: number, payload: Record<string, unknown>) =>
    api.patch<Homework>(`/homework/homework/${id}/`, payload),
  remove: (id: number) => api.delete<void>(`/homework/homework/${id}/`),

  evaluationSheet: (id: number) =>
    api.get<EvaluationSheetRow[]>(`/homework/homework/${id}/evaluations/`),
  evaluate: (id: number, entries: EvaluationEntry[]) =>
    api.post<{ created: number; updated: number }>(
      `/homework/homework/${id}/evaluate/`,
      { entries }
    ),

  report: (params: ListParams) =>
    api.get<HomeworkReportRow[]>("/homework/report/", { params }),

  /** `export=csv`, not `format=csv` — DRF reserves `format`. */
  reportCsvUrl: (params: ListParams) => {
    const url = new URL(`${API_BASE_URL}/homework/report/`);
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
    url.searchParams.set("export", "csv");
    return url.toString();
  },
};
