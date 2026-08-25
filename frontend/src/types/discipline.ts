/** Discipline. Severity is a defined scale — legacy had no severity at all. */

export interface IncidentCategory {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
  type_count: number;
}

export type Severity = "minor" | "moderate" | "serious" | "critical";
export type IncidentStatus = "open" | "in_progress" | "resolved" | "withdrawn";

export interface IncidentType {
  id: number;
  category: number;
  category_name: string;
  name: string;
  description: string;
  default_severity: Severity;
  default_severity_display: string;
  is_active: boolean;
  label: string;
}

export interface IncidentAction {
  id: number;
  incident: number;
  taken_on: string;
  action: string;
  detail: string;
  taken_by: number | null;
  taken_by_name: string | null;
}

export interface Incident {
  id: number;
  reference: string;
  learner: number;
  learner_name: string;
  admission_no: string;
  class_section: number | null;
  academic_year: number;
  incident_type: number;
  type_label: string;
  category_name: string;
  severity: Severity;
  severity_display: string;
  occurred_on: string;
  location: string;
  description: string;
  /** A real person. Legacy had `reported_by` as a free-text form field. */
  reported_by: number | null;
  reported_by_name: string | null;
  reported_to: number | null;
  reported_to_name: string | null;
  status: IncidentStatus;
  status_display: string;
  action_taken: string;
  outcome: string;
  resolved_on: string | null;
  resolved_by: number | null;
  withdrawn_reason: string;
  guardian_informed_on: string | null;
  /** Accumulate — legacy overwrote a single `action_taken` column. */
  actions: IncidentAction[];
  /** Both derived from the status — there is no separate flag. */
  is_open: boolean;
  needs_follow_up: boolean;
}

export interface IncidentLogRow {
  incident: number;
  reference: string;
  learner: number;
  admission_no: string;
  name: string;
  class_section: string;
  category: string;
  type: string;
  severity: Severity;
  severity_display: string;
  occurred_on: string;
  status: IncidentStatus;
  status_display: string;
  reported_by: string;
  guardian_informed_on: string | null;
}

export interface IncidentLog {
  date_from: string | null;
  date_to: string | null;
  rows: IncidentLogRow[];
  total: number;
}

export interface DisciplineFollowUpRow {
  incident: number;
  reference: string;
  admission_no: string;
  name: string;
  type: string;
  severity: Severity;
  severity_display: string;
  occurred_on: string;
  days_open: number;
  guardian_informed: boolean;
}

export interface DisciplineFollowUps {
  as_of: string;
  rows: DisciplineFollowUpRow[];
  total: number;
}

export interface LearnerRecordRow {
  incident: number;
  reference: string;
  category: string;
  type: string;
  severity: Severity;
  severity_display: string;
  occurred_on: string;
  description: string;
  status: IncidentStatus;
  status_display: string;
  outcome: string;
  resolved_on: string | null;
  withdrawn_reason: string;
  actions: { taken_on: string; action: string; taken_by: string }[];
}

export interface LearnerRecord {
  learner: { id: number; name: string };
  rows: LearnerRecordRow[];
}

export interface TypeSummaryRow {
  type: number;
  category: string;
  name: string;
  default_severity: string;
  total: number;
  open: number;
  closed: number;
}

export interface TypeSummary {
  date_from: string | null;
  date_to: string | null;
  rows: TypeSummaryRow[];
  total: number;
}

export const SEVERITIES: { value: Severity; label: string }[] = [
  { value: "minor", label: "Minor" },
  { value: "moderate", label: "Moderate" },
  { value: "serious", label: "Serious" },
  { value: "critical", label: "Critical" },
];

export const INCIDENT_STATUSES: { value: IncidentStatus; label: string }[] = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "Being dealt with" },
  { value: "resolved", label: "Resolved" },
  { value: "withdrawn", label: "Withdrawn" },
];

/** Severities that require an outcome before an incident can be closed. */
export const ESCALATED: Severity[] = ["serious", "critical"];
