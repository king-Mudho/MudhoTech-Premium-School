/**
 * Reports.
 *
 * ★ Every entry in the catalogue carries the route it resolves to and the
 * permission that route enforces. Legacy's sidebar linked seven
 * `Fixedassetsreports` methods to a controller that defined four — three were
 * plain 404s, and the four that existed rendered the balance sheet view with no
 * data behind it.
 */

export interface ReportEntry {
  key: string;
  name: string;
  description: string;
  group: string;
  group_name: string;
  /** The API path, resolved server-side from the route itself. */
  path: string;
  module: string;
  action: string;
  parameters: string[];
  exportable: boolean;
}

export interface ReportGroup {
  key: string;
  name: string;
  reports: ReportEntry[];
}

export interface AccountLine {
  code: string;
  name: string;
  amount: string;
}

export interface CashFlowOperating {
  surplus: string;
  non_cash_charges: AccountLine[];
  non_cash_total: string;
  working_capital_assets: AccountLine[];
  working_capital_liabilities: AccountLine[];
  working_capital_total: string;
  total: string;
}

export interface CashFlowSection {
  rows: AccountLine[];
  total: string;
}

export interface UnclassifiedAccount {
  code: string;
  name: string;
  amount: string;
  hint: string;
}

export interface CashFlowStatement {
  date_from: string;
  date_to: string;
  operating: CashFlowOperating;
  investing: CashFlowSection;
  financing: CashFlowSection;
  opening_cash: string;
  closing_cash: string;
  movement: string;
  explained: string;
  difference: string;
  /** ★ Whether the statement ties back to the cash accounts. */
  reconciles: boolean;
  /** Named when it does not — the accounts to classify. */
  unclassified: UnclassifiedAccount[];
  cash_accounts: number;
}

export interface ConsistencyCheck {
  name: string;
  passed: boolean;
  expected: string | null;
  actual: string | null;
  note: string;
}

export interface StatementPack {
  date_from: string;
  date_to: string;
  trial_balance: Record<string, unknown>;
  income_statement: Record<string, unknown>;
  balance_sheet: Record<string, unknown>;
  cash_flow: CashFlowStatement;
  /** ★ The checks legacy printed the inputs to and never made. */
  checks: ConsistencyCheck[];
  consistent: boolean;
}

export type AssetGrouping = "category" | "method" | "location" | "department";

export const ASSET_GROUPINGS: { value: AssetGrouping; label: string }[] = [
  { value: "category", label: "Category" },
  { value: "method", label: "Depreciation method" },
  { value: "location", label: "Location" },
  { value: "department", label: "Department" },
];

export interface AssetListingRow {
  code: string;
  name: string;
  serial_number: string;
  location: string;
  purchase_date: string;
  cost: string;
  accumulated_depreciation: string;
  impairment: string;
  net_book_value: string;
  status: string;
}

export interface AssetListingGroup {
  label: string;
  count: number;
  rows: AssetListingRow[];
  cost: string;
  accumulated_depreciation: string;
  impairment: string;
  net_book_value: string;
}

export interface AssetListing {
  group_by: AssetGrouping;
  group_label: string;
  groups: AssetListingGroup[];
  total_assets: number;
  total_cost: string;
  total_accumulated_depreciation: string;
  total_impairment: string;
  total_net_book_value: string;
}

export interface ImpairmentRow {
  id: number;
  asset_code: string;
  asset_name: string;
  category: string;
  impairment_date: string;
  carrying_amount: string;
  recoverable_amount: string;
  loss: string;
  reason: string;
  posted: boolean;
}

export interface ImpairmentReport {
  date_from: string | null;
  date_to: string | null;
  rows: ImpairmentRow[];
  total: number;
  total_loss: string;
}
