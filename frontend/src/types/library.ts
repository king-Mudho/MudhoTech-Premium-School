/** The library. Money is a decimal STRING. */
import type { Money } from "./billing";

export type { Money };

export interface Book {
  id: number;
  accession_no: string;
  title: string;
  author: string;
  publisher: string;
  isbn: string;
  subject: number | null;
  subject_name: string | null;
  rack: string;
  published_on: string | null;
  unit_cost: Money;
  total_copies: number;
  description: string;
  is_active: boolean;
  /** Derived from loans — never a stored flag. */
  copies_on_loan: number;
  copies_available: number;
}

export type MemberStatus = "active" | "suspended" | "closed";

export interface LibraryMember {
  id: number;
  card_no: string;
  learner: number | null;
  staff: number | null;
  name: string;
  /** "learner" or "staff" — two real keys, not a polymorphic string. */
  kind: string;
  borrowing_limit: number;
  joined_on: string;
  status: MemberStatus;
  note: string;
  books_on_loan: number;
}

export interface Loan {
  id: number;
  book: number;
  book_title: string;
  accession_no: string;
  member: number;
  member_name: string;
  card_no: string;
  issued_on: string;
  /** Set on issue and never overwritten — legacy destroyed this on return. */
  due_on: string;
  /** Null means still out. There is no separate flag to disagree with it. */
  returned_on: string | null;
  renewals: number;
  fine: Money;
  fine_waived: boolean;
  is_lost: boolean;
  note: string;
  days_overdue: number;
  is_overdue: boolean;
}

export interface OverdueRow {
  loan: number;
  book: string;
  accession_no: string;
  member: string;
  card_no: string;
  kind: string;
  issued_on: string;
  due_on: string;
  days_overdue: number;
  fine: Money;
}

export interface OverdueReport {
  as_of: string;
  rows: OverdueRow[];
  total_fine: Money;
}

export interface CatalogueRow {
  book: number;
  accession_no: string;
  title: string;
  author: string;
  subject: string | null;
  rack: string;
  total_copies: number;
  on_loan: number;
  available: number;
}

export interface Catalogue {
  rows: CatalogueRow[];
  total_titles: number;
  total_copies: number;
  total_available: number;
}

export interface LibrarySettings {
  loan_period_days: number;
  fine_per_day: Money;
  max_fine_per_loan: Money | null;
  renewals_allowed: number;
  updated_at: string;
}

export const MEMBER_STATUS_LABEL: Record<MemberStatus, string> = {
  active: "Active",
  suspended: "Suspended",
  closed: "Closed",
};
