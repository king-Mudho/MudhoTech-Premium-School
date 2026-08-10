import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Account,
  AccountType,
  BalanceSheet,
  BankReconciliation,
  CashPosition,
  FinanceSettings,
  FiscalPeriod,
  GLIntegrity,
  IncomeStatement,
  JournalEntry,
  Ledger,
  ReconciliationSummary,
  TrialBalance,
} from "@/types/finance";

type ListParams = Record<string, string | number | boolean | undefined | null>;

/** `export=csv`, not `format=csv` — DRF reserves `format`. */
function csvUrl(path: string, params?: ListParams) {
  const url = new URL(`${API_BASE_URL}${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  }
  url.searchParams.set("export", "csv");
  return url.toString();
}

export interface JournalLineInput {
  account: number;
  debit?: string;
  credit?: string;
  description?: string;
}

export const financeService = {
  // ---------------------------------------------------------- chart
  listAccountTypes: (params?: ListParams) =>
    api.get<Paginated<AccountType>>("/finance/account-types/", { params }),
  listAccounts: (params?: ListParams) =>
    api.get<Paginated<Account>>("/finance/accounts/", { params }),
  createAccount: (payload: Partial<Account>) =>
    api.post<Account>("/finance/accounts/", payload),
  updateAccount: (id: number, payload: Partial<Account>) =>
    api.patch<Account>(`/finance/accounts/${id}/`, payload),
  accountBalance: (id: number, asOf?: string) =>
    api.get<{ code: string; name: string; balance: string; normal_balance: string }>(
      `/finance/accounts/${id}/balance/`,
      { params: asOf ? { as_of: asOf } : undefined }
    ),

  // ---------------------------------------------------------- periods
  listPeriods: (params?: ListParams) =>
    api.get<Paginated<FiscalPeriod>>("/finance/periods/", { params }),
  createPeriod: (payload: Partial<FiscalPeriod>) =>
    api.post<FiscalPeriod>("/finance/periods/", payload),
  /** Refused while any draft entry remains in the period. */
  closePeriod: (id: number) =>
    api.post<FiscalPeriod>(`/finance/periods/${id}/close/`),
  reopenPeriod: (id: number) =>
    api.post<FiscalPeriod>(`/finance/periods/${id}/reopen/`),

  // ---------------------------------------------------------- entries
  listEntries: (params?: ListParams) =>
    api.get<Paginated<JournalEntry>>("/finance/entries/", { params }),
  getEntry: (id: number) => api.get<JournalEntry>(`/finance/entries/${id}/`),
  /** The whole entry in one request — never a line at a time. */
  createEntry: (payload: {
    entry_date: string;
    narration: string;
    reference?: string;
    lines: JournalLineInput[];
    post: boolean;
  }) => api.post<JournalEntry>("/finance/entries/", payload),
  postEntry: (id: number) =>
    api.post<JournalEntry>(`/finance/entries/${id}/post/`),
  /** Posted entries are corrected by reversal, never edited or deleted. */
  reverseEntry: (id: number, onDate?: string) =>
    api.post<JournalEntry>(
      `/finance/entries/${id}/reverse/`,
      onDate ? { on_date: onDate } : {}
    ),
  deleteDraft: (id: number) => api.delete(`/finance/entries/${id}/`),

  // ---------------------------------------------------------- reports
  trialBalance: (params?: ListParams) =>
    api.get<TrialBalance>("/finance/trial-balance/", { params }),
  trialBalanceCsvUrl: (params?: ListParams) =>
    csvUrl("/finance/trial-balance/", params),

  ledger: (account: number, params?: ListParams) =>
    api.get<Ledger>("/finance/ledger/", { params: { account, ...params } }),
  ledgerCsvUrl: (account: number, params?: ListParams) =>
    csvUrl("/finance/ledger/", { account, ...params }),

  /** With an account: that cash book. Without: the whole cash position. */
  cashBook: (account: number, params?: ListParams) =>
    api.get<Ledger>("/finance/cash-book/", { params: { account, ...params } }),
  cashPosition: (params?: ListParams) =>
    api.get<CashPosition>("/finance/cash-book/", { params }),
  cashBookCsvUrl: (params?: ListParams) => csvUrl("/finance/cash-book/", params),

  incomeStatement: (dateFrom: string, dateTo: string) =>
    api.get<IncomeStatement>("/finance/income-statement/", {
      params: { date_from: dateFrom, date_to: dateTo },
    }),
  incomeStatementCsvUrl: (dateFrom: string, dateTo: string) =>
    csvUrl("/finance/income-statement/", { date_from: dateFrom, date_to: dateTo }),

  balanceSheet: (asOf?: string) =>
    api.get<BalanceSheet>("/finance/balance-sheet/", {
      params: asOf ? { as_of: asOf } : undefined,
    }),
  balanceSheetCsvUrl: (asOf?: string) =>
    csvUrl("/finance/balance-sheet/", { as_of: asOf }),

  glIntegrity: (params?: ListParams) =>
    api.get<GLIntegrity>("/finance/gl-integrity/", { params }),
  glIntegrityCsvUrl: (params?: ListParams) =>
    csvUrl("/finance/gl-integrity/", params),

  // ------------------------------------------------- bank reconciliation
  listReconciliations: (params?: ListParams) =>
    api.get<Paginated<BankReconciliation>>("/finance/reconciliations/", { params }),
  openReconciliation: (payload: {
    account: number;
    statement_date: string;
    statement_balance: string;
    note?: string;
  }) => api.post<BankReconciliation>("/finance/reconciliations/", payload),
  reconciliationSummary: (id: number) =>
    api.get<ReconciliationSummary>(`/finance/reconciliations/${id}/summary/`),
  clearLine: (id: number, line: number) =>
    api.post<ReconciliationSummary>(`/finance/reconciliations/${id}/clear/`, { line }),
  unclearLine: (id: number, line: number) =>
    api.post<ReconciliationSummary>(`/finance/reconciliations/${id}/unclear/`, { line }),
  /** Refused unless the difference is exactly zero. */
  completeReconciliation: (id: number) =>
    api.post<BankReconciliation>(`/finance/reconciliations/${id}/complete/`),
  reopenReconciliation: (id: number) =>
    api.post<BankReconciliation>(`/finance/reconciliations/${id}/reopen/`),

  // ---------------------------------------------------------- settings
  settings: () => api.get<FinanceSettings>("/finance/settings/"),
  updateSettings: (payload: Partial<FinanceSettings>) =>
    api.patch<FinanceSettings>("/finance/settings/", payload),
};
