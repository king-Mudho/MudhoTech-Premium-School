/**
 * Multi-currency.
 *
 * Rates, like money, are decimal STRINGS. Never parse one into a number: a rate
 * of 2000 against a base of 4 decimal places is exactly the situation where
 * binary floating point loses cents, and it is what the legacy system did.
 */
export type Rate = string;

export interface Currency {
  id: number;
  code: string;
  name: string;
  symbol: string;
  decimal_places: number;
  is_base: boolean;
  is_active: boolean;
}

export type RateSource = "manual" | "bank" | "official" | "imported";

export interface ExchangeRate {
  id: number;
  currency: number;
  currency_code: string;
  rate: Rate;
  effective_from: string;
  source: RateSource;
  note: string;
  created_at: string;
}

/** One row of the "rates in force on a date" schedule. */
export interface CurrentRateRow {
  currency: string;
  name: string;
  /** Null when no rate has ever been recorded for this currency. */
  rate: Rate | null;
  effective_from: string | null;
  is_base: boolean;
  /**
   * True when the currency is active but has no rate. Surfaced rather than
   * silently treated as zero — which is what the legacy system did.
   */
  missing: boolean;
}

export interface CurrentRates {
  base_currency: string;
  on_date: string;
  results: CurrentRateRow[];
}

export interface RateHistoryRow {
  currency: string;
  rate: Rate;
  effective_from: string;
  source: RateSource;
  note: string;
  recorded_at: string;
}

export interface ConversionResult {
  amount: string;
  from_currency: string;
  to_currency: string;
  on_date: string;
  converted: string;
}

export type RateIssue = "no_rate" | "stale_gap" | "stale_current";

export interface RateIntegrityRow {
  currency: string;
  effective_from: string | null;
  rate: Rate | null;
  issue: RateIssue;
  detail: string;
}
