import { API_BASE_URL, api } from "./client";
import type {
  AttendanceVsPerformance,
  Breakdown,
  BreakdownLevel,
  BreakdownMeasures,
  Dashboard,
  SeriesDescriptor,
  Trend,
} from "@/types/analytics";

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

export const analyticsService = {
  /**
   * ★ Headline numbers. Each KPI is filtered by the permission of the module it
   * came from, so a BI grant alone returns an empty list rather than the fee
   * ledger.
   */
  dashboard: (params?: { date_from?: string; date_to?: string }) =>
    api.get<Dashboard>("/analytics/dashboard/", { params }),

  series: () => api.get<SeriesDescriptor[]>("/analytics/series/"),
  trend: (params: { series: string; date_from: string; date_to: string }) =>
    api.get<Trend>("/analytics/trend/", { params }),
  trendCsvUrl: (params: ListParams) => csvUrl("/analytics/trend/", params),

  breakdownMeasures: () => api.get<BreakdownMeasures>("/analytics/breakdown/measures/"),
  /** One measure at the school, grade or class level, plus its make-up. */
  breakdown: (params: {
    measure: string;
    level: BreakdownLevel;
    grade?: number | null;
    date_from: string;
    date_to: string;
  }) => api.get<Breakdown>("/analytics/breakdown/", { params }),
  breakdownCsvUrl: (params: ListParams) => csvUrl("/analytics/breakdown/", params),

  attendanceVsPerformance: (params: {
    date_from: string;
    date_to: string;
    class_section?: number;
  }) =>
    api.get<AttendanceVsPerformance>("/analytics/attendance-vs-performance/", {
      params,
    }),
  attendanceVsPerformanceCsvUrl: (params: ListParams) =>
    csvUrl("/analytics/attendance-vs-performance/", params),
};
