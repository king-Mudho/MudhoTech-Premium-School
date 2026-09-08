import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  AttendanceSummary,
  AttendanceType,
  ClassAttendanceDay,
  MarkEntry,
  MarkResult,
  RegisterRow,
  StaffAttendanceRow,
} from "@/types/attendance";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const attendanceService = {
  listTypes: (params?: ListParams) =>
    api.get<Paginated<AttendanceType>>("/attendance/types/", { params }),

  register: (academic_year: number, class_section: number, date: string) =>
    api.get<RegisterRow[]>("/attendance/register/", {
      params: { academic_year, class_section, date },
    }),

  markRegister: (payload: {
    academic_year: number;
    class_section: number;
    date: string;
    entries: MarkEntry[];
  }) => api.post<MarkResult>("/attendance/register/mark/", payload),

  markHoliday: (payload: {
    academic_year: number;
    class_section: number;
    date: string;
    remark?: string;
  }) => api.post<MarkResult>("/attendance/register/holiday/", payload),

  /** The staff register, read back. `staff-marks` is read-only server-side. */
  listStaffMarks: (params?: ListParams) =>
    api.get<Paginated<StaffAttendanceRow>>("/attendance/staff-marks/", { params }),

  markStaffRegister: (payload: {
    date: string;
    entries: { staff: number; attendance_type: number; remark?: string }[];
  }) => api.post<MarkResult>("/attendance/staff/mark/", payload),

  summary: (enrolment: number, date_from?: string, date_to?: string) =>
    api.get<AttendanceSummary>("/attendance/summary/", {
      params: { enrolment, date_from, date_to },
    }),

  report: (
    academic_year: number,
    class_section: number,
    date_from: string,
    date_to: string
  ) =>
    api.get<ClassAttendanceDay[]>("/attendance/report/", {
      params: { academic_year, class_section, date_from, date_to },
    }),

  /**
   * CSV download URL. Note `export=csv`, not `format=csv` — DRF reserves
   * `format` for content negotiation.
   */
  reportCsvUrl: (
    academic_year: number,
    class_section: number,
    date_from: string,
    date_to: string
  ) => {
    const url = new URL(`${API_BASE_URL}/attendance/report/`);
    url.searchParams.set("academic_year", String(academic_year));
    url.searchParams.set("class_section", String(class_section));
    url.searchParams.set("date_from", date_from);
    url.searchParams.set("date_to", date_to);
    url.searchParams.set("export", "csv");
    return url.toString();
  },
};
