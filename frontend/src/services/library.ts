import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Book,
  Catalogue,
  LibraryMember,
  LibrarySettings,
  Loan,
  OverdueReport,
} from "@/types/library";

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

export const libraryService = {
  listBooks: (params?: ListParams) =>
    api.get<Paginated<Book>>("/library/books/", { params }),
  createBook: (payload: Partial<Book>) => api.post<Book>("/library/books/", payload),
  updateBook: (id: number, payload: Partial<Book>) =>
    api.patch<Book>(`/library/books/${id}/`, payload),

  listMembers: (params?: ListParams) =>
    api.get<Paginated<LibraryMember>>("/library/members/", { params }),
  createMember: (payload: Partial<LibraryMember>) =>
    api.post<LibraryMember>("/library/members/", payload),
  memberHistory: (id: number) =>
    api.get<Record<string, unknown>>(`/library/members/${id}/history/`),

  listLoans: (params?: ListParams) =>
    api.get<Paginated<Loan>>("/library/loans/", { params }),
  issue: (payload: {
    book: number;
    member: number;
    issued_on?: string;
    due_on?: string;
  }) => api.post<Loan>("/library/loans/", payload),
  /** Writes `returned_on`; `due_on` is untouched. */
  returnBook: (
    id: number,
    payload: { returned_on?: string; waive_fine?: boolean; note?: string } = {}
  ) => api.post<Loan>(`/library/loans/${id}/return/`, payload),
  renew: (id: number) => api.post<Loan>(`/library/loans/${id}/renew/`),
  markLost: (id: number) => api.post<Loan>(`/library/loans/${id}/lost/`),

  overdue: (params?: ListParams) =>
    api.get<OverdueReport>("/library/overdue/", { params }),
  overdueCsvUrl: (params?: ListParams) => csvUrl("/library/overdue/", params),

  catalogue: (params?: ListParams) =>
    api.get<Catalogue>("/library/catalogue/", { params }),
  catalogueCsvUrl: (params?: ListParams) => csvUrl("/library/catalogue/", params),

  settings: () => api.get<LibrarySettings>("/library/settings/"),
  updateSettings: (payload: Partial<LibrarySettings>) =>
    api.patch<LibrarySettings>("/library/settings/", payload),
};
