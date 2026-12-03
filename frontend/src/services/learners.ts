import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Enrolment,
  AdmissionApplication,
  AdmissionDocument,
  Guardian,
  House,
  LearnerCategory,
  LearnerDetail,
  LearnerGuardianLink,
  LearnerListItem,
  LearnerSummary,
  PromotionResult,
} from "@/types/learners";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const learnersService = {
  summary: () => api.get<LearnerSummary>("/learners/summary/"),

  list: (params?: ListParams) =>
    api.get<Paginated<LearnerListItem>>("/learners/learners/", { params }),
  get: (id: number) => api.get<LearnerDetail>(`/learners/learners/${id}/`),
  create: (payload: Record<string, unknown>) =>
    api.post<LearnerDetail>("/learners/learners/", payload),
  update: (id: number, payload: Record<string, unknown>) =>
    api.patch<LearnerDetail>(`/learners/learners/${id}/`, payload),
  withdraw: (id: number) => api.delete<void>(`/learners/learners/${id}/`),
  setActive: (id: number, is_active: boolean) =>
    api.post<LearnerDetail>(`/learners/learners/${id}/set-active/`, { is_active }),
  siblings: (id: number) =>
    api.get<LearnerListItem[]>(`/learners/learners/${id}/siblings/`),
  addGuardian: (
    id: number,
    payload: { guardian: number; relationship?: string; is_primary?: boolean }
  ) => api.post<LearnerGuardianLink>(`/learners/learners/${id}/guardians/`, payload),

  /** CSV download — the browser handles it, so build the URL rather than fetching. */
  exportUrl: (params?: ListParams) => {
    const url = new URL(`${API_BASE_URL}/learners/learners/export/`);
    for (const [key, value] of Object.entries(params ?? {})) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
    return url.toString();
  },

  listGuardians: (params?: ListParams) =>
    api.get<Paginated<Guardian>>("/learners/guardians/", { params }),
  createGuardian: (payload: Record<string, unknown>) =>
    api.post<Guardian>("/learners/guardians/", payload),
  updateGuardian: (id: number, payload: Record<string, unknown>) =>
    api.patch<Guardian>(`/learners/guardians/${id}/`, payload),
  provisionPortalLogin: (kind: "learners" | "guardians", id: number, temporaryPassword: string) =>
    api.post<{ username: string; must_change_password: boolean }>(`/learners/${kind}/${id}/portal-login/`, { temporary_password: temporaryPassword }),

  listEnrolments: (params?: ListParams) =>
    api.get<Paginated<Enrolment>>("/learners/enrolments/", { params }),
  listApplications: (learner: number, page = 1) =>
    api.get<Paginated<AdmissionApplication>>("/learners/applications/", { params: { learner, page } }),
  createApplication: (payload: Record<string, unknown>) =>
    api.post<AdmissionApplication>("/learners/applications/", payload),
  applicationAction: (id: number, action: "submit" | "approve" | "reject" | "return-for-correction", payload: Record<string, unknown> = {}) =>
    api.post<AdmissionApplication>(`/learners/applications/${id}/${action}/`, payload),
  updateApplication: (id: number, payload: Record<string, unknown> & { expected_revision: number }) =>
    api.patch<AdmissionApplication>(`/learners/applications/${id}/`, payload),
  recordApplicationConsent: (id: number, payload: { guardian: number; kind: string; granted: boolean; version: string; expected_consent_id: number | null; expected_consent_revision: number | null }) =>
    api.post<AdmissionApplication>(`/learners/applications/${id}/consents/`, payload),
  listApplicationDocuments: (application: number, page = 1) =>
    api.get<Paginated<AdmissionDocument>>("/learners/application-documents/", { params: { application, page } }),
  uploadApplicationDocument: (body: FormData) =>
    api.post<AdmissionDocument>("/learners/application-documents/upload/", body),
  verifyApplicationDocument: (id: number) =>
    api.post<AdmissionDocument>(`/learners/application-documents/${id}/verify/`),
  applicationDocumentDownloadUrl: (id: number) => `${API_BASE_URL}/learners/application-documents/${id}/download/`,
  enrol: (payload: {
    learner: number;
    academic_year: number;
    class_section: number;
    roll_no?: string;
  }) => api.post<Enrolment>("/learners/enrolments/", payload),
  transfer: (id: number, payload: { class_section: number; roll_no?: string }) =>
    api.post<Enrolment>(`/learners/enrolments/${id}/transfer/`, payload),

  classRegister: (academic_year: number, class_section: number) =>
    api.get<Enrolment[]>("/learners/class-register/", {
      params: { academic_year, class_section },
    }),

  promote: (payload: {
    from_year: number;
    to_year: number;
    mapping: Record<string, number>;
    learner_ids?: number[];
  }) => api.post<PromotionResult>("/learners/promote/", payload),

  listCategories: (params?: ListParams) =>
    api.get<Paginated<LearnerCategory>>("/learners/categories/", { params }),
  listHouses: (params?: ListParams) =>
    api.get<Paginated<House>>("/learners/houses/", { params }),
};
