import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  ConversionResult,
  CurrentRates,
  Currency,
  ExchangeRate,
  RateHistoryRow,
  RateIntegrityRow,
} from "@/types/currency";

type ListParams = Record<string, string | number | boolean | undefined | null>;

/** `export=csv`, not `format=csv` — DRF reserves `format` for negotiation. */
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

/**
 * Currencies live under `/settings/` — they are Foundation configuration and
 * there is exactly one endpoint for them. Rates live under `/currency/`.
 */
export const currencyService = {
  listCurrencies: (params?: ListParams) =>
    api.get<Paginated<Currency>>("/settings/currencies/", { params }),
  baseCurrency: () => api.get<Currency>("/settings/currencies/base/"),
  createCurrency: (payload: Partial<Currency>) =>
    api.post<Currency>("/settings/currencies/", payload),
  updateCurrency: (id: number, payload: Partial<Currency>) =>
    api.patch<Currency>(`/settings/currencies/${id}/`, payload),
  /** Guarded server-side: blocked once any rate exists. */
  setBaseCurrency: (id: number) =>
    api.post<Currency>(`/settings/currencies/${id}/set-base/`),

  listRates: (params?: ListParams) =>
    api.get<Paginated<ExchangeRate>>("/currency/exchange-rates/", { params }),
  /**
   * Record a rate. There is deliberately no update or delete — rates are
   * append-only so that past reports stay reproducible.
   */
  recordRate: (payload: {
    currency: number;
    rate: string;
    effective_from: string;
    source?: string;
    note?: string;
  }) => api.post<ExchangeRate>("/currency/exchange-rates/", payload),

  currentRates: (onDate?: string) =>
    api.get<CurrentRates>("/currency/exchange-rates/current/", {
      params: onDate ? { on_date: onDate } : undefined,
    }),
  currentRatesCsvUrl: (onDate?: string) =>
    csvUrl("/currency/exchange-rates/current/", { on_date: onDate }),

  rateHistory: (currency?: string) =>
    api.get<{ results: RateHistoryRow[] }>("/currency/exchange-rates/history/", {
      params: currency ? { currency } : undefined,
    }),
  rateHistoryCsvUrl: (currency?: string) =>
    csvUrl("/currency/exchange-rates/history/", { currency }),

  convert: (payload: {
    amount: string;
    from_currency: string;
    to_currency: string;
    on_date?: string;
  }) => api.post<ConversionResult>("/currency/convert/", payload),

  rateIntegrity: () =>
    api.get<{ generated_on: string; results: RateIntegrityRow[] }>(
      "/currency/rate-integrity/"
    ),
  rateIntegrityCsvUrl: () => csvUrl("/currency/rate-integrity/"),
};
