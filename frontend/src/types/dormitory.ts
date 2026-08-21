/** Dormitory. Money is a decimal STRING; bed counts are integers. */
import type { Money } from "./billing";

export type { Money };

export type HostelType = "boys" | "girls" | "mixed";

export interface Hostel {
  id: number;
  code: string;
  name: string;
  hostel_type: HostelType;
  hostel_type_display: string;
  address: string;
  warden: number | null;
  warden_name: string | null;
  /** What the house can hold. Legacy captured this and read it never. */
  intake: number;
  description: string;
  is_active: boolean;
  room_count: number;
}

export interface RoomType {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
}

export interface Room {
  id: number;
  hostel: number;
  hostel_name: string;
  room_type: number;
  room_type_name: string;
  room_no: string;
  bed_count: number;
  /** Legacy's `cost_per_bed float(10,2)`, written by four controllers, read by none. */
  boarding_fee: Money;
  description: string;
  is_active: boolean;
  label: string;
  /** Counted from the allocations — never a stored figure. */
  beds_taken: number;
  beds_free: number;
}

export interface RoomAllocation {
  id: number;
  learner: number;
  learner_name: string;
  admission_no: string;
  room: number;
  hostel_name: string;
  room_no: string;
  academic_year: number;
  academic_year_name: string;
  allocated_on: string;
  /** Its own field. Vacating never overwrites `allocated_on`. */
  vacated_on: string | null;
  vacate_reason: string;
  note: string;
  /** Derived from the dates — there is no flag. */
  is_current: boolean;
}

export interface OccupancyRow {
  room: number;
  hostel: string;
  hostel_type: string;
  room_no: string;
  room_type: string;
  beds: number;
  taken: number;
  free: number;
  is_full: boolean;
  boarding_fee: Money;
  expected_fees: Money;
}

export interface OccupancyReport {
  as_of: string | null;
  rows: OccupancyRow[];
  total_beds: number;
  total_taken: number;
  total_free: number;
  expected_fees: Money;
}

export interface BoarderRollRow {
  allocation: number;
  learner: number;
  admission_no: string;
  name: string;
  gender: string;
  hostel: string;
  room_no: string;
  room_type: string;
  allocated_on: string;
  boarding_fee: Money;
}

export interface BoarderRoll {
  as_of: string | null;
  rows: BoarderRollRow[];
  total_boarders: number;
}

export interface HostelSummaryRow {
  hostel: number;
  code: string;
  name: string;
  hostel_type: string;
  rooms: number;
  beds: number;
  taken: number;
  free: number;
  intake: number;
  over_intake: boolean;
}

export interface HostelSummary {
  as_of: string | null;
  rows: HostelSummaryRow[];
}

export interface LearnerHistoryRow {
  allocation: number;
  hostel: string;
  room_no: string;
  academic_year: string;
  allocated_on: string;
  vacated_on: string | null;
  vacate_reason: string;
  is_current: boolean;
}

export interface LearnerHistory {
  learner: { id: number; name: string };
  rows: LearnerHistoryRow[];
}

export const HOSTEL_TYPES: { value: HostelType; label: string }[] = [
  { value: "mixed", label: "Mixed" },
  { value: "girls", label: "Girls" },
  { value: "boys", label: "Boys" },
];
