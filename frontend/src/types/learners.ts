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
  guardian_username: string | null;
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
  middle_name: string;
  last_name: string;
  full_name: string;
  date_of_birth: string | null;
  gender: Gender;
  nationality: string;
  country_of_birth: string;
  place_of_birth: string;
  home_language: string;
  other_languages: string;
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

export interface AdmissionApplication {
  id: number;
  learner: number;
  learner_name: string;
  academic_year: number;
  academic_year_name?: string;
  term: number;
  term_name?: string;
  class_section: number;
  class_section_label?: string;
  admission_type: "new" | "transfer" | "returning";
  school_level: "primary" | "secondary";
  status: "draft" | "review" | "approved" | "rejected";
  enrolment: number | null;
  rejection_reason: string;
  created_at: string;
  updated_at: string;
  revision: number;
  boarding: boolean;
  transport_required: boolean;
  fee_responsible_guardian: number | null;
  previous_school_name: string;
  previous_grade: string;
  transfer_reason: string;
  academic_summary: string;
  transport_requirements: string;
  boarding_requirements: string;
  remarks: string;
  emergency_contacts: { full_name: string; relationship: string; phone: string; alternative_phone: string; address: string; priority: number; authorised_to_collect: boolean }[];
  consents: { id: number; revision: number; guardian: number; kind: string; granted: boolean; version: string; recorded_at: string }[];
  document_requirements: { document_type: string; label: string; required_at: "submission" | "approval"; verification_required: boolean; met: boolean }[];
  events: { action: string; note: string; details: Record<string, unknown>; actor: number | null; occurred_at: string }[];
}

export interface AdmissionDocument {
  id: number;
  application: number;
  document_type: string;
  title: string;
  created_at: string;
  verified_at: string | null;
  verified_by: number | null;
}

export interface PromotionResult {
  promoted: number;
  skipped: number;
  promoted_learners: number[];
  skipped_details: { learner: number; reason: string }[];
  /** Learners placed without their old roll number because it was taken. */
  roll_numbers_cleared: { learner: number; roll_no: string }[];
}
