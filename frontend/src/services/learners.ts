import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Enrolment,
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

  listEnrolments: (params?: ListParams) =>
    api.get<Paginated<Enrolment>>("/learners/enrolments/", { params }),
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
