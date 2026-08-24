/** Sport. Money is a decimal STRING; squad sizes are integers. */
import type { Money } from "./billing";

export type { Money };

export interface Sport {
  id: number;
  code: string;
  name: string;
  description: string;
  is_active: boolean;
  team_count: number;
}

export type TeamGender = "any" | "boys" | "girls";

export interface Team {
  id: number;
  /** A key. Legacy joined on `sportcode varchar(200)`. */
  sport: number;
  sport_name: string;
  name: string;
  /** Belongs to the team, not the sport — legacy had it on both. */
  age_group: string;
  gender: TeamGender;
  gender_display: string;
  /** A real person. Legacy had `coachname varchar(200)`. */
  coach: number | null;
  coach_name: string | null;
  academic_year: number;
  academic_year_name: string;
  venue: string;
  fee: Money;
  max_players: number;
  description: string;
  is_active: boolean;
  label: string;
  /** Counted from the memberships. */
  player_count: number;
}

export interface SportCharge {
  id: number;
  membership: number;
  term: number;
  term_name: string;
  invoice_line: number;
  invoice_number: string;
  amount: Money;
}

export interface TeamMembership {
  id: number;
  learner: number;
  learner_name: string;
  admission_no: string;
  team: number;
  team_label: string;
  sport_name: string;
  /** Copied when the learner joins. */
  fee: Money;
  position: string;
  joined_on: string;
  /** Its own field. Leaving never overwrites `joined_on`. */
  left_on: string | null;
  leave_reason: string;
  note: string;
  /** Derived from the dates — there is no flag. */
  is_current: boolean;
  charges: SportCharge[];
}

export interface TeamSheetRow {
  membership: number;
  learner: number;
  admission_no: string;
  name: string;
  sport: string;
  team: string;
  position: string;
  joined_on: string;
  fee: Money;
  coach: string;
}

export interface TeamSheet {
  as_of: string | null;
  rows: TeamSheetRow[];
  total_players: number;
  total_fee: Money;
}

export interface TeamSummaryRow {
  team: number;
  sport: string;
  name: string;
  age_group: string;
  gender: string;
  coach: string;
  venue: string;
  players: number;
  max_players: number;
  is_full: boolean;
  fee: Money;
  fee_total: Money;
}

export interface TeamSummary {
  as_of: string | null;
  rows: TeamSummaryRow[];
  total_players: number;
  total_fee: Money;
}

export interface SportHistoryRow {
  membership: number;
  sport: string;
  team: string;
  position: string;
  joined_on: string;
  left_on: string | null;
  leave_reason: string;
  fee: Money;
  is_current: boolean;
  terms_charged: string[];
}

export interface SportHistory {
  learner: { id: number; name: string };
  rows: SportHistoryRow[];
}

export interface UnchargedPlayerRow {
  membership: number;
  admission_no: string;
  name: string;
  team: string;
  fee: Money;
}

export interface UnchargedPlayers {
  term: string;
  rows: UnchargedPlayerRow[];
  total_uncharged: number;
  total_fee: Money;
}

export interface ChargeTeamResult {
  charged: number;
  skipped: { learner: string; code: string; reason: string }[];
}

export const TEAM_GENDERS: { value: TeamGender; label: string }[] = [
  { value: "any", label: "Mixed" },
  { value: "boys", label: "Boys" },
  { value: "girls", label: "Girls" },
];
