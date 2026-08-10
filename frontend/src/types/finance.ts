/**
 * The finance cluster.
 *
 * Every amount is a decimal STRING. The frontend never adds, subtracts or
 * balances anything — a trial balance that balances in the browser and not in
 * the database would be worse than useless.
 */
import type { Money } from "./billing";

export type { Money };

export type AccountClass =
  | "asset"
  | "liability"
  | "equity"
  | "income"
  | "expense";

export type NormalBalance = "debit" | "credit";

export interface AccountType {
  id: number;
  name: string;
  account_class: AccountClass;
  normal_balance: NormalBalance;
  description: string;
  sequence: number;
  is_active: boolean;
}

export interface Account {
  id: number;
  code: string;
  name: string;
  type: number;
  type_name: string;
  account_class: AccountClass;
  normal_balance: NormalBalance;
  parent: number | null;
  parent_code: string | null;
  description: string;
  is_cash_account: boolean;
  is_bank_account: boolean;
  currency: number | null;
  currency_code: string | null;
  /** Only leaf accounts can be posted to. */
  is_postable: boolean;
  is_active: boolean;
}

export interface FiscalPeriod {
  id: number;
  academic_year: number | null;
  name: string;
  start_date: string;
  end_date: string;
  is_closed: boolean;
  closed_at: string | null;
}

export type EntryStatus = "draft" | "posted" | "reversed";

export type EntrySource =
  | "manual"
  | "billing_invoice"
  | "billing_payment"
  | "billing_discount"
  | "reversal";

export interface JournalLine {
  id: number;
  account: number;
  account_code: string;
  account_name: string;
  debit: Money;
  credit: Money;
  description: string;
  sequence: number;
}

export interface JournalEntry {
  id: number;
  number: string;
  entry_date: string;
  period: number;
  period_name: string;
  narration: string;
  reference: string;
  status: EntryStatus;
  source: EntrySource;
  reverses: number | null;
  reversed_by_number: string | null;
  posted_at: string | null;
  posted_by: number | null;
  posted_by_name: string | null;
  lines: JournalLine[];
  total_debit: Money;
  total_credit: Money;
  is_balanced: boolean;
}

export interface TrialBalanceRow {
  account_id: number;
  code: string;
  name: string;
  account_class: AccountClass;
  type: string;
  debit: Money;
  credit: Money;
}

export interface TrialBalance {
  date_from: string | null;
  date_to: string | null;
  rows: TrialBalanceRow[];
  total_debit: Money;
  total_credit: Money;
  /** False means the data is corrupt, not that a filter is wrong. */
  balanced: boolean;
}

export interface LedgerRow {
  date: string;
  entry: string;
  entry_id: number;
  narration: string;
  reference: string;
  debit: Money;
  credit: Money;
  /** Computed on read — never a stored column. */
  balance: Money;
}

export interface Ledger {
  account: { id: number; code: string; name: string };
  date_from: string | null;
  date_to: string | null;
  opening_balance: Money;
  rows: LedgerRow[];
  closing_balance: Money;
}

export interface CashPositionRow {
  code: string;
  name: string;
  is_bank_account: boolean;
  currency: string | null;
  balance: Money;
}

export interface CashPosition {
  as_of: string | null;
  rows: CashPositionRow[];
  total: Money;
}

export interface StatementLine {
  code: string;
  name: string;
  type: string;
  amount: Money;
}

export interface IncomeStatement {
  date_from: string;
  date_to: string;
  income: StatementLine[];
  expenses: StatementLine[];
  total_income: Money;
  total_expenses: Money;
  surplus: Money;
}

export interface BalanceSheet {
  as_of: string;
  assets: StatementLine[];
  liabilities: StatementLine[];
  equity: StatementLine[];
  total_assets: Money;
  total_liabilities: Money;
  total_equity: Money;
  retained_surplus: Money;
  total_liabilities_and_equity: Money;
  balanced: boolean;
}

export interface BankReconciliation {
  id: number;
  account: number;
  account_code: string;
  account_name: string;
  statement_date: string;
  statement_balance: Money;
  status: "open" | "completed";
  completed_at: string | null;
  note: string;
}

export interface UnclearedRow {
  line_id: number;
  date: string;
  entry: string;
  narration: string;
  debit: Money;
  credit: Money;
}

export interface ReconciliationSummary {
  id: number;
  account: { code: string; name: string };
  statement_date: string;
  statement_balance: Money;
  status: "open" | "completed";
  book_balance: Money;
  cleared_count: number;
  uncleared_total: Money;
  uncleared: UnclearedRow[];
  expected_bank_balance: Money;
  difference: Money;
  reconciled: boolean;
}

export interface UnpostedDocument {
  kind: "invoice" | "payment";
  number: string;
  date: string;
  amount: Money;
}

export interface GLIntegrity {
  auto_post_billing: boolean;
  results: UnpostedDocument[];
}

export interface FinanceSettings {
  auto_post_billing: boolean;
  updated_at: string;
}

export const ACCOUNT_CLASS_LABEL: Record<AccountClass, string> = {
  asset: "Asset",
  liability: "Liability",
  equity: "Equity",
  income: "Income",
  expense: "Expense",
};

export const ENTRY_SOURCE_LABEL: Record<EntrySource, string> = {
  manual: "Manual journal",
  billing_invoice: "Invoice raised",
  billing_payment: "Payment received",
  billing_discount: "Discount applied",
  reversal: "Reversal",
};
