export type SubjectType = "theory" | "practical";

export interface Section {
  id: number;
  name: string;
  is_active: boolean;
}

export interface ClassSection {
  id: number;
  class_level: number;
  class_level_name: string;
  section: number;
  section_name: string;
  label: string;
  is_active: boolean;
}

export interface ClassLevel {
  id: number;
  name: string;
  sequence: number;
  is_active: boolean;
  class_sections: ClassSection[];
}

export interface Subject {
  id: number;
  name: string;
  code: string;
  subject_type: SubjectType;
  is_active: boolean;
}

export interface SubjectAllocation {
  id: number;
  academic_year: number;
  academic_year_name: string;
  class_section: number;
  class_section_label: string;
  subject: number;
  subject_name: string;
  teacher: number;
  teacher_name: string;
  note: string;
  is_active: boolean;
}

export interface ClassTeacher {
  id: number;
  academic_year: number;
  class_section: number;
  class_section_label: string;
  teacher: number;
  teacher_name: string;
  is_primary: boolean;
}

export interface TimetableSlot {
  id: number;
  allocation: number;
  day_of_week: number;
  day_name: string;
  start_time: string;
  end_time: string;
  room: string;
  subject_name: string;
  teacher_name: string;
  class_section_label: string;
}

export interface DayChoice {
  value: number;
  label: string;
}

export interface AcademicSummary {
  class_levels: number;
  sections: number;
  class_sections: number;
  subjects: number;
  allocations: number;
  timetable_slots: number;
}
