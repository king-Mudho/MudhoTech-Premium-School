/**
 * Medical.
 *
 * ★ `MedicalAlert` and `MedicalRecord` are deliberately separate types behind
 * separate permissions. A class teacher is told what to do about a child's
 * allergy; they are not handed the consultation history.
 */

export interface MedicalPractitioner {
  id: number;
  name: string;
  practice_name: string;
  phone: string;
  email: string;
  address: string;
  notes: string;
  is_active: boolean;
}

export interface AllergyType {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
  alert_count: number;
}

export type AlertKind = "allergy" | "condition" | "medication" | "dietary";
export type AlertSeverity = "low" | "moderate" | "severe" | "life_threatening";

export interface MedicalAlert {
  id: number;
  learner: number;
  learner_name: string;
  admission_no: string;
  kind: AlertKind;
  kind_display: string;
  allergy_type: number | null;
  allergy_name: string | null;
  summary: string;
  severity: AlertSeverity;
  severity_display: string;
  action_required: string;
  medication_location: string;
  starts_on: string | null;
  ends_on: string | null;
  is_active: boolean;
  /** Severe and life-threatening alerts reach a class teacher's list. */
  is_staff_visible: boolean;
}

/** The clinical detail. Behind `medical.record`, and every read is logged. */
export interface MedicalRecord {
  id: number;
  learner: number;
  learner_name: string;
  admission_no: string;
  practitioner: number | null;
  practitioner_name: string | null;
  alert: number | null;
  recorded_on: string;
  condition: string;
  duration: string;
  symptoms: string;
  treatment: string;
  outcome: string;
  follow_up_on: string | null;
  reported_by: string;
}

/** ★ What a class teacher sees — no condition, no practitioner, no notes. */
export interface StaffAlertRow {
  alert: number;
  learner: number;
  admission_no: string;
  name: string;
  kind: string;
  summary: string;
  severity: AlertSeverity;
  severity_display: string;
  action_required: string;
  medication_location: string;
}

export interface StaffAlerts {
  as_of: string;
  rows: StaffAlertRow[];
  total: number;
}

export interface MedicalHistoryRow {
  record: number;
  recorded_on: string;
  condition: string;
  duration: string;
  practitioner: string;
  symptoms: string;
  treatment: string;
  outcome: string;
  follow_up_on: string | null;
  reported_by: string;
}

export interface MedicalHistory {
  learner: { id: number; name: string };
  rows: MedicalHistoryRow[];
  total: number;
}

export interface FollowUpRow {
  record: number;
  learner: number;
  admission_no: string;
  name: string;
  condition: string;
  recorded_on: string;
  follow_up_on: string;
  days_overdue: number;
  practitioner: string;
}

export interface FollowUps {
  as_of: string;
  rows: FollowUpRow[];
  total: number;
}

export interface AccessLogRow {
  id: number;
  user: string;
  learner: string;
  admission_no: string;
  action: string;
  accessed_at: string;
  note: string;
}

export interface AccessLog {
  date_from: string | null;
  date_to: string | null;
  rows: AccessLogRow[];
  total: number;
}

export const ALERT_KINDS: { value: AlertKind; label: string }[] = [
  { value: "allergy", label: "Allergy" },
  { value: "condition", label: "Ongoing condition" },
  { value: "medication", label: "Regular medication" },
  { value: "dietary", label: "Dietary requirement" },
];

export const ALERT_SEVERITIES: { value: AlertSeverity; label: string }[] = [
  { value: "low", label: "Low" },
  { value: "moderate", label: "Moderate" },
  { value: "severe", label: "Severe" },
  { value: "life_threatening", label: "Life-threatening" },
];

/** Severities that reach staff — kept in step with the backend. */
export const STAFF_VISIBLE: AlertSeverity[] = ["severe", "life_threatening"];
