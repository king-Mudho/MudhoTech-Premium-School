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
