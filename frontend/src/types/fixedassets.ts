/** Fixed assets. Every amount is a decimal STRING; the browser never computes. */
import type { Money } from "./billing";

export type { Money };

export type DepreciationBasis =
  | "straight_line"
  | "reducing_balance"
  | "units_of_production";

export interface DepreciationMethod {
  id: number;
  name: string;
  basis: DepreciationBasis;
  /** Percent per year. Reducing balance requires it. */
  annual_rate: string | null;
  useful_life_years: number | null;
  total_units: string | null;
  initial_allowance_percent: string;
  description: string;
  is_active: boolean;
}

export interface AssetCategory {
  id: number;
  code: string;
  name: string;
  description: string;
  default_method: number | null;
  default_method_name: string | null;
  asset_account: number | null;
  accumulated_depreciation_account: number | null;
  depreciation_expense_account: number | null;
  /** Whether the category is wired to the ledger. Drives GL integration. */
  is_postable: boolean;
  is_active: boolean;
}

export type AssetStatus = "in_use" | "disposed" | "written_off";

export interface Asset {
  id: number;
  code: string;
  name: string;
  description: string;
  category: number;
  category_name: string;
  parent: number | null;
  serial_number: string;
  units: number;
  purchase_date: string;
  in_service_date: string;
  cost: Money;
  residual_value: Money;
  insured_value: Money | null;
  replacement_cost: Money | null;
  method: number | null;
  method_name: string | null;
  department: number | null;
  department_name: string | null;
  custodian: number | null;
  custodian_name: string | null;
  location: string;
  supplier: string;
  status: AssetStatus;
  /** Whether the cost was put onto the balance sheet. */
  is_capitalised: boolean;
}

export interface AssetRegisterRow {
  id: number;
  code: string;
  name: string;
  category: string;
  status: AssetStatus;
  purchase_date: string;
  cost: Money;
  accumulated_depreciation: Money;
  net_book_value: Money;
  department: string | null;
  custodian: string | null;
  location: string;
}

export interface AssetRegister {
  as_of: string | null;
  rows: AssetRegisterRow[];
  total_cost: Money;
  total_accumulated_depreciation: Money;
  total_net_book_value: Money;
}

export type ChargeReason =
  | "no_method"
  | "not_in_use"
  | "fully_depreciated"
  | "not_yet_in_service"
  | null;

export interface PreviewRow {
  asset_id: number;
  code: string;
  name: string;
  category: string;
  method: string | null;
  cost: Money;
  opening_accumulated: Money;
  amount: Money;
  closing_accumulated: Money;
  net_book_value: Money;
  /** Why the charge is zero. An operator needs to see this. */
  reason: ChargeReason;
}

export interface RunPreview {
  period_start: string;
  period_end: string;
  rows: PreviewRow[];
  total: Money;
}

export interface DepreciationCharge {
  id: number;
  asset: number;
  asset_code: string;
  asset_name: string;
  method_name: string;
  opening_accumulated: Money;
  amount: Money;
  closing_accumulated: Money;
  net_book_value: Money;
  units_used: string | null;
}

export interface DepreciationRun {
  id: number;
  period_start: string;
  period_end: string;
  status: "draft" | "posted";
  note: string;
  posted_at: string | null;
  journal_entry: number | null;
  journal_entry_number: string | null;
  charges: DepreciationCharge[];
  total: Money;
}

export type DisposalKind = "sale" | "scrap" | "write_off";

export interface AssetDisposal {
  id: number;
  asset: number;
  asset_code: string;
  asset_name: string;
  kind: DisposalKind;
  disposal_date: string;
  proceeds: Money;
  accumulated_at_disposal: Money;
  net_book_value: Money;
  /** Positive is a gain. */
  gain_or_loss: Money;
  note: string;
  journal_entry: number | null;
  journal_entry_number: string | null;
}

export const BASIS_LABEL: Record<DepreciationBasis, string> = {
  straight_line: "Straight line",
  reducing_balance: "Reducing balance",
  units_of_production: "Units of production",
};

export const ASSET_STATUS_LABEL: Record<AssetStatus, string> = {
  in_use: "In use",
  disposed: "Disposed",
  written_off: "Written off",
};

export const CHARGE_REASON_LABEL: Record<string, string> = {
  no_method: "No depreciation method",
  not_in_use: "Not in use",
  fully_depreciated: "Fully depreciated",
  not_yet_in_service: "Not yet in service",
};

export const DISPOSAL_KIND_LABEL: Record<DisposalKind, string> = {
  sale: "Sold",
  scrap: "Scrapped",
  write_off: "Written off",
};
