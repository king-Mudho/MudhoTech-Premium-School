export type EvaluationStatus =
  | "complete"
  | "incomplete"
  | "not_submitted"
  | "excused";

export interface Homework {
  id: number;
  academic_year: number;
  academic_year_name: string;
  class_section: number;
  class_section_label: string;
  subject: number;
  subject_name: string;
  assigned_by: number | null;
  assigned_by_name: string | null;
  title: string;
  description: string;
  attachment: string | null;
  assigned_on: string;
  due_on: string;
  is_active: boolean;
  is_overdue: boolean;
  evaluated_count: number;
}

export interface EvaluationSheetRow {
  enrolment: number;
  learner_name: string;
  admission_no: string;
  roll_no: string;
  status: EvaluationStatus | null;
  remark: string;
  evaluated: boolean;
}

export interface EvaluationEntry {
  enrolment: number;
  status: EvaluationStatus;
  remark?: string;
}

export interface HomeworkReportRow {
  homework: number;
  title: string;
  class_section: string;
  subject: string;
  assigned_on: string;
  due_on: string;
  expected: number;
  evaluated: number;
  complete: number;
  completion_rate: number | null;
}

export const EVALUATION_STATUSES: { value: EvaluationStatus; label: string }[] = [
  { value: "complete", label: "Complete" },
  { value: "incomplete", label: "Incomplete" },
  { value: "not_submitted", label: "Not submitted" },
  { value: "excused", label: "Excused" },
];
