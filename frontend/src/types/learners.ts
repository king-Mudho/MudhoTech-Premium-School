export type Gender = "female" | "male" | "other";
export type GuardianRelationship = "mother" | "father" | "guardian" | "other";

export interface LearnerCategory {
  id: number;
  name: string;
  is_active: boolean;
}

export interface House {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
}

export interface Guardian {
  id: number;
  first_name: string;
  last_name: string;
  full_name: string;
  phone: string;
  email: string;
  occupation: string;
  address: string;
  photo: string | null;
  is_active: boolean;
  username: string | null;
  learner_count: number;
}

export interface LearnerGuardianLink {
  id: number;
  learner: number;
  guardian: number;
  guardian_name: string;
  guardian_phone: string;
  relationship: GuardianRelationship;
  is_primary: boolean;
}

export interface Enrolment {
  id: number;
  learner: number;
  learner_name: string;
  admission_no: string;
  academic_year: number;
  academic_year_name: string;
  class_section: number;
  class_section_label: string;
  roll_no: string;
  enrolled_on: string;
  is_active: boolean;
}

export interface LearnerDocument {
  id: number;
  learner: number;
  title: string;
  file: string;
  created_at: string;
}

export interface LearnerListItem {
  id: number;
  admission_no: string;
  first_name: string;
  last_name: string;
  full_name: string;
  gender: Gender;
  date_of_birth: string | null;
  phone: string;
  category_name: string | null;
  house_name: string | null;
  is_active: boolean;
  current_class: string | null;
}

export interface LearnerDetail {
  id: number;
  admission_no: string;
  first_name: string;
  last_name: string;
  full_name: string;
  date_of_birth: string | null;
  gender: Gender;
  admitted_on: string;
  category: number | null;
  house: number | null;
  photo: string | null;
  phone: string;
  email: string;
  blood_group: string;
  religion: string;
  current_address: string;
  permanent_address: string;
  previous_school: string;
  note: string;
  is_active: boolean;
  deactivated_on: string | null;
  username: string | null;
  guardian_links: LearnerGuardianLink[];
  enrolments: Enrolment[];
  documents: LearnerDocument[];
}

export interface LearnerSummary {
  total: number;
  active: number;
  inactive: number;
  guardians: number;
  enrolments: number;
}

export interface PromotionResult {
  promoted: number;
  skipped: number;
  promoted_learners: number[];
  skipped_details: { learner: number; reason: string }[];
}
