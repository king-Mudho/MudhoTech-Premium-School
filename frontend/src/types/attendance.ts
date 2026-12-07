export type AttendanceCode =
  | "present"
  | "absent"
  | "late"
  | "late_excused"
  | "half_day"
  | "holiday";

export interface AttendanceType {
  id: number;
  code: AttendanceCode;
  name: string;
  /** Plain text — legacy stored raw HTML here. */
  short_code: string;
  applies_to: "learner" | "staff" | "both";
  counts_as_absence: boolean;
  is_excluded_from_rate: boolean;
  sequence: number;
  is_active: boolean;
}

export interface RegisterRow {
  enrolment: number;
  learner_id: number;
  learner_name: string;
  admission_no: string;
  roll_no: string;
  attendance_type: number | null;
  attendance_code: AttendanceCode | null;
  remark: string;
  marked: boolean;
}

export interface MarkEntry {
  enrolment: number;
  attendance_type: number;
  remark?: string;
}

export interface MarkResult {
  created: number;
  updated: number;
  newly_absent: number[];
}

export interface AttendanceSummary {
  totals: { code: string; name: string; count: number }[];
  days_recorded: number;
  days_counted: number;
  days_present: number;
  attendance_rate: number | null;
}

export interface ClassAttendanceDay {
  date: string;
  total: number;
  present: number;
  absent: number;
  /** Marks excluded from the rate (holidays); not counted as present. */
  holiday: number;
}

/** One staff member's mark for one day. Legacy had no staff register at all. */
export interface StaffAttendanceRow {
  id: number;
  staff: number;
  staff_name: string;
  employee_id: string;
  date: string;
  attendance_type: number;
  attendance_code: AttendanceCode;
  attendance_name: string;
  remark: string;
}
