/**
 * BI — dashboards and analytics.
 *
 * ★ Legacy's BI suite had 41 methods and 2 permission checks, and nine of its
 * report views were the balance sheet copy-pasted with two lines changed.
 */

export type KpiUnit = "count" | "percent" | "money";

export interface Kpi {
  key: string;
  label: string;
  /** Null when the figure cannot be computed — never a misleading zero. */
  value: string | number | null;
  unit: KpiUnit;
  /** The module the figure came from, and whose permission gates it. */
  module: string;
  note: string;
  /** Set instead of a value when there is no denominator. */
  unavailable: string;
}

export interface Dashboard {
  date_from: string;
  date_to: string;
  academic_year: string;
  kpis: Kpi[];
}

export interface SeriesDescriptor {
  key: string;
  label: string;
  module: string;
  measures: string[];
}

export interface TrendPoint {
  month: string;
  start: string;
  end: string;
  [measure: string]: string | number | null;
}

export interface Trend {
  series: string;
  label: string;
  measures: string[];
  date_from: string;
  date_to: string;
  points: TrendPoint[];
  months: number;
}

export interface InsightRow {
  learner: string;
  admission_no: string;
  class_section: string;
  attendance_rate: number;
  average_score: number;
  results_counted: number;
  days_counted: number;
}

export interface AttendanceVsPerformance {
  date_from: string;
  date_to: string;
  academic_year: string;
  class_section: string | null;
  rows: InsightRow[];
  sample: number;
  minimum_sample: number;
  /** ★ False when the sample is too small to support the claim. */
  reportable: boolean;
  coefficient: number | null;
  interpretation: string;
  mean_attendance: number | null;
  mean_score: number | null;
  excluded_note: string;
}
