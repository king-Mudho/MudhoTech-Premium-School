import { api } from "./client";
import type {
  AcademicTerm,
  AcademicYear,
  CurrentContext,
  Currency,
  GradeScale,
  NumberSequence,
  Paginated,
  School,
  SchoolLogo,
} from "@/types/api";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const settingsService = {
  currentContext: () => api.get<CurrentContext>("/settings/current-context/"),

  getSchool: () => api.get<School>("/settings/school/"),
  updateSchool: (payload: Partial<School>) =>
    api.patch<School>("/settings/school/", payload),
  getSchoolLogo: () => api.get<SchoolLogo>("/settings/school/logo/"),
  /** Multipart `file`; the server checks it and re-encodes it as PNG. */
  uploadSchoolLogo: (form: FormData) => api.post<School>("/settings/school/logo/", form),
  removeSchoolLogo: () => api.delete<School>("/settings/school/logo/"),

  listAcademicYears: (params?: ListParams) =>
    api.get<Paginated<AcademicYear>>("/settings/academic-years/", { params }),
  createAcademicYear: (payload: Partial<AcademicYear>) =>
    api.post<AcademicYear>("/settings/academic-years/", payload),
  setCurrentYear: (id: number) =>
    api.post<AcademicYear>(`/settings/academic-years/${id}/set-current/`),

  listTerms: (params?: ListParams) =>
    api.get<Paginated<AcademicTerm>>("/settings/academic-terms/", { params }),
  createTerm: (payload: Partial<AcademicTerm>) =>
    api.post<AcademicTerm>("/settings/academic-terms/", payload),
  updateTerm: (id: number, payload: Partial<AcademicTerm>) =>
    api.patch<AcademicTerm>(`/settings/academic-terms/${id}/`, payload),
  setCurrentTerm: (id: number) =>
    api.post<AcademicTerm>(`/settings/academic-terms/${id}/set-current/`),

  listCurrencies: (params?: ListParams) =>
    api.get<Paginated<Currency>>("/settings/currencies/", { params }),

  listGradeScales: (params?: ListParams) =>
    api.get<Paginated<GradeScale>>("/settings/grade-scales/", { params }),

  listNumberSequences: (params?: ListParams) =>
    api.get<Paginated<NumberSequence>>("/settings/number-sequences/", { params }),
  /**
   * Adjust the presentation of a sequence (prefix, zero-padding). The counter
   * itself is monotonic and allocated under a row lock — BR-BIL-002 — so it is
   * never rewound here.
   */
  updateNumberSequence: (
    id: number,
    payload: Partial<Pick<NumberSequence, "prefix" | "padding">>
  ) =>
    api.patch<NumberSequence>(`/settings/number-sequences/${id}/`, payload),
};
