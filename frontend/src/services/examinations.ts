import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  ClassResultRow,
  Exam,
  ExamPaper,
  MarkEntry,
  MarksSheetRow,
  ReportCard,
} from "@/types/examinations";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const examinationsService = {
  listExams: (params?: ListParams) =>
    api.get<Paginated<Exam>>("/examinations/exams/", { params }),
  getExam: (id: number) => api.get<Exam>(`/examinations/exams/${id}/`),
  createExam: (payload: Record<string, unknown>) =>
    api.post<Exam>("/examinations/exams/", payload),
  publish: (id: number, is_published: boolean) =>
    api.post<Exam>(`/examinations/exams/${id}/publish/`, { is_published }),
  classResults: (id: number, class_section: number) =>
    api.get<ClassResultRow[]>(`/examinations/exams/${id}/results/`, {
      params: { class_section },
    }),
  classResultsCsvUrl: (id: number, class_section: number) => {
    const url = new URL(`${API_BASE_URL}/examinations/exams/${id}/results/`);
    url.searchParams.set("class_section", String(class_section));
    url.searchParams.set("export", "csv");
    return url.toString();
  },

  listPapers: (params?: ListParams) =>
    api.get<Paginated<ExamPaper>>("/examinations/papers/", { params }),
  createPaper: (payload: Record<string, unknown>) =>
    api.post<ExamPaper>("/examinations/papers/", payload),
  getPaper: (id: number) => api.get<ExamPaper>(`/examinations/papers/${id}/`),

  marksSheet: (paperId: number) =>
    api.get<MarksSheetRow[]>(`/examinations/papers/${paperId}/marks/`),
  recordMarks: (paperId: number, entries: MarkEntry[]) =>
    api.post<{ created: number; updated: number }>(
      `/examinations/papers/${paperId}/marks/record/`,
      { entries }
    ),

  reportCard: (enrolment: number, exam: number) =>
    api.get<ReportCard>("/examinations/report-card/", {
      params: { enrolment, exam },
    }),
};
