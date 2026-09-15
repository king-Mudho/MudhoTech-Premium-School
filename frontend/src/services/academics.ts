import { api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  AcademicSummary,
  ClassLevel,
  ClassSection,
  ClassTeacher,
  DayChoice,
  Section,
  Subject,
  SubjectAllocation,
  TimetableSlot,
} from "@/types/academics";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const academicsService = {
  summary: () => api.get<AcademicSummary>("/academics/summary/"),
  days: () => api.get<DayChoice[]>("/academics/days/"),

  listClassLevels: (params?: ListParams) =>
    api.get<Paginated<ClassLevel>>("/academics/class-levels/", { params }),
  createClassLevel: (payload: {
    name: string;
    sequence: number;
    section_ids: number[];
  }) => api.post<ClassLevel>("/academics/class-levels/", payload),
  updateClassLevel: (
    id: number,
    payload: Partial<{ name: string; sequence: number; section_ids: number[] }>
  ) => api.patch<ClassLevel>(`/academics/class-levels/${id}/`, payload),
  deleteClassLevel: (id: number) =>
    api.delete<void>(`/academics/class-levels/${id}/`),

  listSections: (params?: ListParams) =>
    api.get<Paginated<Section>>("/academics/sections/", { params }),
  createSection: (payload: { name: string }) =>
    api.post<Section>("/academics/sections/", payload),
  deleteSection: (id: number) => api.delete<void>(`/academics/sections/${id}/`),

  listClassSections: (params?: ListParams) =>
    api.get<Paginated<ClassSection>>("/academics/class-sections/", { params }),

  listSubjects: (params?: ListParams) =>
    api.get<Paginated<Subject>>("/academics/subjects/", { params }),
  createSubject: (payload: Partial<Subject>) =>
    api.post<Subject>("/academics/subjects/", payload),
  updateSubject: (id: number, payload: Partial<Subject>) =>
    api.patch<Subject>(`/academics/subjects/${id}/`, payload),
  deleteSubject: (id: number) => api.delete<void>(`/academics/subjects/${id}/`),

  listAllocations: (params?: ListParams) =>
    api.get<Paginated<SubjectAllocation>>("/academics/subject-allocations/", {
      params,
    }),
  createAllocation: (payload: {
    academic_year: number;
    class_section: number;
    subject: number;
    teacher: number;
    note?: string;
  }) => api.post<SubjectAllocation>("/academics/subject-allocations/", payload),
  deleteAllocation: (id: number) =>
    api.delete<void>(`/academics/subject-allocations/${id}/`),

  listClassTeachers: (params?: ListParams) =>
    api.get<Paginated<ClassTeacher>>("/academics/class-teachers/", { params }),
  createClassTeacher: (payload: {
    academic_year: number;
    class_section: number;
    teacher: number;
    is_primary?: boolean;
  }) => api.post<ClassTeacher>("/academics/class-teachers/", payload),
  deleteClassTeacher: (id: number) =>
    api.delete<void>(`/academics/class-teachers/${id}/`),

  listTimetableSlots: (params?: ListParams) =>
    api.get<Paginated<TimetableSlot>>("/academics/timetable-slots/", { params }),
  createTimetableSlot: (payload: Partial<TimetableSlot>) =>
    api.post<TimetableSlot>("/academics/timetable-slots/", payload),
  deleteTimetableSlot: (id: number) =>
    api.delete<void>(`/academics/timetable-slots/${id}/`),
  classWeek: (class_section: number, academic_year: number) =>
    api.get<TimetableSlot[]>("/academics/timetable-slots/class-week/", {
      params: { class_section, academic_year },
    }),
  teacherWeek: (teacher: number, academic_year: number) =>
    api.get<TimetableSlot[]>("/academics/timetable-slots/teacher-week/", {
      params: { teacher, academic_year },
    }),
};
