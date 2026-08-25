/**
 * Help Desk / Front Office.
 *
 * ★ Every register now has a status, an owner as a key, and timestamps. Legacy
 * recorded an intake and stopped — and `complaint`, the one that most needed a
 * resolution state, had no status column at all.
 */

export type TicketStatus = "open" | "in_progress" | "resolved" | "closed";
export type EnquirySource =
  | "walk_in"
  | "phone"
  | "email"
  | "website"
  | "referral"
  | "other";
export type CallDirection = "incoming" | "outgoing";
export type PostalDirection = "dispatch" | "receive";

export interface LookupItem {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
}

export interface ActivityNote {
  id: number;
  enquiry: number | null;
  complaint: number | null;
  noted_on: string;
  note: string;
  noted_by: number | null;
  noted_by_name: string | null;
}

export interface Enquiry {
  id: number;
  reference: string;
  name: string;
  contact: string;
  email: string;
  address: string;
  source: EnquirySource;
  source_display: string;
  /** A key. Legacy's `enquiry.reference varchar(20)` named the table by string. */
  reference_source: number | null;
  reference_source_name: string | null;
  class_level: number | null;
  class_level_name: string | null;
  number_of_children: number;
  enquired_on: string;
  description: string;
  /** A real person. Legacy had `assigned varchar(100)`. */
  assigned_to: number | null;
  assigned_to_name: string | null;
  status: TicketStatus;
  status_display: string;
  /** Nullable — legacy's was `NOT NULL` with no default. */
  follow_up_on: string | null;
  outcome: string;
  closed_on: string | null;
  admitted_learner: number | null;
  /** Accumulate — legacy overwrote one column. */
  notes: ActivityNote[];
  is_open: boolean;
}

export interface Complaint {
  id: number;
  reference: string;
  complaint_type: number;
  complaint_type_name: string;
  source: EnquirySource;
  source_display: string;
  name: string;
  contact: string;
  email: string;
  learner: number | null;
  learner_name: string | null;
  received_on: string;
  description: string;
  assigned_to: number | null;
  assigned_to_name: string | null;
  /** ★ Legacy had no status column at all. */
  status: TicketStatus;
  status_display: string;
  due_on: string | null;
  resolution: string;
  resolved_on: string | null;
  attachment: string | null;
  notes: ActivityNote[];
  is_open: boolean;
  /** Derived — legacy had no due date to be late against. */
  is_overdue: boolean;
}

export interface VisitorLog {
  id: number;
  name: string;
  contact: string;
  email: string;
  purpose: number;
  purpose_name: string;
  visiting: string;
  id_proof: string;
  number_of_people: number;
  /** Real timestamps. Legacy stored these as `varchar(20)`. */
  signed_in_at: string;
  signed_out_at: string | null;
  note: string;
  is_on_site: boolean;
  minutes_on_site: number | null;
}

export interface PhoneCall {
  id: number;
  name: string;
  contact: string;
  direction: CallDirection;
  direction_display: string;
  called_on: string;
  /** A real number. Legacy had `call_dureation varchar(50)`. */
  duration_minutes: number;
  description: string;
  follow_up_on: string | null;
  note: string;
  assigned_to: number | null;
  assigned_to_name: string | null;
}

export interface PostalItem {
  id: number;
  reference_no: string;
  direction: PostalDirection;
  direction_display: string;
  from_title: string;
  to_title: string;
  address: string;
  /** A real date. Legacy had `date varchar(20)`. */
  posted_on: string;
  note: string;
  attachment: string | null;
}

export interface OnSiteRow {
  visit: number;
  name: string;
  purpose: string;
  visiting: string;
  contact: string;
  number_of_people: number;
  signed_in_at: string;
  minutes_so_far: number;
}

export interface OnSite {
  as_of: string;
  rows: OnSiteRow[];
  total_visits: number;
  total_people: number;
}

export interface OpenTicketRow {
  kind: "enquiry" | "complaint";
  id: number;
  reference: string;
  name: string;
  subject: string;
  status: TicketStatus;
  status_display: string;
  assigned_to: string;
  raised_on: string;
  due_on: string | null;
  is_overdue: boolean;
  days_open: number;
}

export interface OpenTickets {
  as_of: string;
  rows: OpenTicketRow[];
  total: number;
  overdue: number;
}

export interface EnquirySummaryRow {
  source: EnquirySource;
  source_display: string;
  total: number;
  open: number;
  admitted: number;
  conversion_pct: number;
}

export interface EnquirySummary {
  date_from: string | null;
  date_to: string | null;
  rows: EnquirySummaryRow[];
  total: number;
  admitted: number;
  conversion_pct: number;
}

export interface CallSummaryRow {
  direction: CallDirection;
  direction_display: string;
  calls: number;
  total_minutes: number;
  average_minutes: number;
}

export interface CallSummary {
  date_from: string | null;
  date_to: string | null;
  rows: CallSummaryRow[];
  total_calls: number;
  total_minutes: number;
}

export interface PostalRegisterRow {
  item: number;
  reference_no: string;
  direction: PostalDirection;
  direction_display: string;
  from_title: string;
  to_title: string;
  posted_on: string;
  note: string;
  has_attachment: boolean;
}

export interface PostalRegister {
  date_from: string | null;
  date_to: string | null;
  rows: PostalRegisterRow[];
  total: number;
}

export const ENQUIRY_SOURCES: { value: EnquirySource; label: string }[] = [
  { value: "walk_in", label: "Walk-in" },
  { value: "phone", label: "Telephone" },
  { value: "email", label: "Email" },
  { value: "website", label: "Website" },
  { value: "referral", label: "Referral" },
  { value: "other", label: "Other" },
];

export const TICKET_STATUSES: { value: TicketStatus; label: string }[] = [
  { value: "open", label: "Open" },
  { value: "in_progress", label: "Being dealt with" },
  { value: "resolved", label: "Resolved" },
  { value: "closed", label: "Closed" },
];

export const CALL_DIRECTIONS: { value: CallDirection; label: string }[] = [
  { value: "incoming", label: "Incoming" },
  { value: "outgoing", label: "Outgoing" },
];

export const POSTAL_DIRECTIONS: { value: PostalDirection; label: string }[] = [
  { value: "dispatch", label: "Dispatched" },
  { value: "receive", label: "Received" },
];
