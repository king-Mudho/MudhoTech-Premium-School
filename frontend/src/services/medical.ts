import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  AccessLog,
  AllergyType,
  FollowUps,
  MedicalAlert,
  MedicalHistory,
  MedicalPractitioner,
  MedicalRecord,
  StaffAlerts,
} from "@/types/medical";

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

export const medicalService = {
  listPractitioners: (params?: ListParams) =>
    api.get<Paginated<MedicalPractitioner>>("/medical/practitioners/", { params }),
  createPractitioner: (payload: Partial<MedicalPractitioner>) =>
    api.post<MedicalPractitioner>("/medical/practitioners/", payload),

  listAllergies: (params?: ListParams) =>
    api.get<Paginated<AllergyType>>("/medical/allergies/", { params }),
  createAllergy: (payload: Partial<AllergyType>) =>
    api.post<AllergyType>("/medical/allergies/", payload),

  listAlerts: (params?: ListParams) =>
    api.get<Paginated<MedicalAlert>>("/medical/alerts/", { params }),
  /** A severe or life-threatening alert must say what to do about it. */
  raiseAlert: (payload: {
    learner: number;
    kind: string;
    summary: string;
    severity?: string;
    allergy_type?: number | null;
    action_required?: string;
    medication_location?: string;
    starts_on?: string;
    ends_on?: string;
  }) => api.post<MedicalAlert>("/medical/alerts/", payload),
  /** Stands the alert down. It stops appearing; it is not destroyed. */
  withdrawAlert: (id: number, payload: { ended_on?: string } = {}) =>
    api.post<MedicalAlert>(`/medical/alerts/${id}/withdraw/`, payload),

  /** Behind `medical.record`. Reading one is logged. */
  listRecords: (params?: ListParams) =>
    api.get<Paginated<MedicalRecord>>("/medical/records/", { params }),
  getRecord: (id: number) => api.get<MedicalRecord>(`/medical/records/${id}/`),
  recordConsultation: (payload: Record<string, unknown>) =>
    api.post<MedicalRecord>("/medical/records/", payload),

  /** ★ The teacher-facing view: what to do, for their own learners. */
  staffAlerts: (params?: ListParams) =>
    api.get<StaffAlerts>("/medical/staff-alerts/", { params }),
  staffAlertsCsvUrl: (params?: ListParams) =>
    csvUrl("/medical/staff-alerts/", params),

  history: (learner: number) =>
    api.get<MedicalHistory>("/medical/history/", { params: { learner } }),

  followUps: (params?: ListParams) =>
    api.get<FollowUps>("/medical/follow-ups/", { params }),
  followUpsCsvUrl: (params?: ListParams) => csvUrl("/medical/follow-ups/", params),

  accessLog: (params?: ListParams) =>
    api.get<AccessLog>("/medical/access-log/", { params }),
  accessLogCsvUrl: (params?: ListParams) => csvUrl("/medical/access-log/", params),
};
