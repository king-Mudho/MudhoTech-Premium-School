export interface Exam {
  id: number;
  academic_year: number;
  academic_year_name: string;
  term: number | null;
  term_name: string | null;
  name: string;
  note: string;
  is_published: boolean;
  is_active: boolean;
  paper_count: number;
}

export interface ExamPaper {
  id: number;
  exam: number;
  exam_name: string;
  class_section: number;
  class_section_label: string;
  subject: number;
  subject_name: string;
  date_of_exam: string | null;
  start_time: string | null;
  end_time: string | null;
  room: string;
  /** Decimal as string — never a JS number. */
  full_marks: string;
  pass_marks: string;
  note: string;
  is_active: boolean;
  result_count: number;
}

export interface MarksSheetRow {
  enrolment: number;
  learner_name: string;
  admission_no: string;
  roll_no: string;
  /** Decimal string, or null when absent / unmarked. */
  marks_obtained: string | null;
  was_present: boolean;
  note: string;
  marked: boolean;
}

export interface MarkEntry {
  enrolment: number;
  marks_obtained?: string | null;
  was_present?: boolean;
  note?: string;
}

export interface ReportCardSubject {
  subject: string;
  full_marks: string;
  pass_marks: string;
  marks_obtained: string | null;
  was_present: boolean;
  percentage: string | null;
  grade: string | null;
  grade_description: string | null;
  passed: boolean;
}

export interface ReportCard {
  learner: string;
  admission_no: string;
  class_section: string;
  exam: string;
  academic_year: string;
  term: string | null;
  subjects: ReportCardSubject[];
  total_obtained: string;
  total_possible: string;
  overall_percentage: string | null;
  overall_grade: string | null;
  subjects_sat: number;
  subjects_absent: number;
}

export interface ClassResultRow {
  enrolment: number;
  learner: string;
  admission_no: string;
  roll_no: string;
  total_obtained: string;
  total_possible: string;
  percentage: string | null;
  grade: string | null;
  papers_marked: number;
  position: number | null;
}

// ----------------------------------------------------------- published reports

export type ReportKind = "term" | "annual";
export type ReportLevel = "primary" | "secondary";
export type ReportStatus = "draft" | "published" | "superseded";

/** A report card drawn in a design-pack layout; frozen once published. */
export interface ReportDocument {
  id: number;
  enrolment: number;
  learner: string;
  learner_id: number;
  admission_no: string;
  class_section: string;
  class_section_id: number;
  academic_year: number;
  academic_year_name: string;
  kind: ReportKind;
  level: ReportLevel;
  exam: number | null;
  exam_name: string | null;
  annual_exams: number[];
  status: ReportStatus;
  version: number;
  supersedes: number | null;
  correction_reason: string;
  /** Learning habits (primary) or academic guidance (secondary). */
  notes: string;
  class_teacher_comment: string;
  headteacher_comment: string;
  next_term_begins: string | null;
  artwork_sha256: string;
  layout_revision: string;
  published_on: string | null;
  published_by_name: string | null;
  page_count: number;
}

/** SVG pages, shown only through `<img>`. Drafts are drawn live. */
export interface ReportPages {
  pages: string[];
  warnings: string[];
  status: ReportStatus;
  width_mm: number;
  height_mm: number;
}

export interface ReportLayoutSample {
  key: string;
  level: ReportLevel;
  kind: ReportKind;
  heading: string;
  primary: string;
  accent: string;
  sample: string;
}

export interface PrepareReportsResult {
  created: number;
  existing: number;
  skipped: { learner: string; code: string; reason: string }[];
}
