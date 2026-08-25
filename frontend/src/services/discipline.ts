import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  DisciplineFollowUps,
  Incident,
  IncidentAction,
  IncidentCategory,
  IncidentLog,
  IncidentType,
  LearnerRecord,
  TypeSummary,
} from "@/types/discipline";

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

export const disciplineService = {
  listCategories: (params?: ListParams) =>
    api.get<Paginated<IncidentCategory>>("/discipline/categories/", { params }),
  createCategory: (payload: Partial<IncidentCategory>) =>
    api.post<IncidentCategory>("/discipline/categories/", payload),

  listTypes: (params?: ListParams) =>
    api.get<Paginated<IncidentType>>("/discipline/types/", { params }),
  createType: (payload: Record<string, unknown>) =>
    api.post<IncidentType>("/discipline/types/", payload),

  listIncidents: (params?: ListParams) =>
    api.get<Paginated<Incident>>("/discipline/incidents/", { params }),
  getIncident: (id: number) => api.get<Incident>(`/discipline/incidents/${id}/`),
  /** Severity defaults from the type; a reporter can raise it. */
  logIncident: (payload: {
    learner: number;
    incident_type: number;
    academic_year: number;
    description: string;
    occurred_on?: string;
    severity?: string;
    class_section?: number | null;
    location?: string;
    reported_by?: number | null;
    reported_to?: number | null;
  }) => api.post<Incident>("/discipline/incidents/", payload),
  /** Accumulates — it does not overwrite the previous action. */
  addAction: (
    id: number,
    payload: {
      action: string;
      taken_on?: string;
      detail?: string;
      taken_by?: number | null;
    }
  ) => api.post<IncidentAction>(`/discipline/incidents/${id}/actions/`, payload),
  /** An `approve` action. A serious incident must record how it ended. */
  resolve: (
    id: number,
    payload: { outcome?: string; resolved_on?: string; resolved_by?: number | null }
  ) => api.post<Incident>(`/discipline/incidents/${id}/resolve/`, payload),
  /** Withdrawn, never deleted — and it says why. */
  withdraw: (id: number, payload: { reason: string }) =>
    api.post<Incident>(`/discipline/incidents/${id}/withdraw/`, payload),
  guardianInformed: (id: number, payload: { informed_on?: string } = {}) =>
    api.post<Incident>(`/discipline/incidents/${id}/guardian-informed/`, payload),

  log: (params?: ListParams) =>
    api.get<IncidentLog>("/discipline/log/", { params }),
  logCsvUrl: (params?: ListParams) => csvUrl("/discipline/log/", params),

  followUps: (params?: ListParams) =>
    api.get<DisciplineFollowUps>("/discipline/follow-ups/", { params }),
  followUpsCsvUrl: (params?: ListParams) =>
    csvUrl("/discipline/follow-ups/", params),

  learnerRecord: (learner: number) =>
    api.get<LearnerRecord>("/discipline/record/", { params: { learner } }),

  summary: (params?: ListParams) =>
    api.get<TypeSummary>("/discipline/summary/", { params }),
  summaryCsvUrl: (params?: ListParams) => csvUrl("/discipline/summary/", params),
};
