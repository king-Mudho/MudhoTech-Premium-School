import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Download,
  DownloadCategory,
  NeverFetchedReport,
  UsageReport,
  Visibility,
} from "@/types/downloads";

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

export interface SharePayload {
  title: string;
  category: number;
  file: File;
  visibility: Visibility;
  roles?: number[];
  classSections?: number[];
  note?: string;
  availableFrom?: string;
  availableUntil?: string;
}

export const downloadsService = {
  listCategories: (params?: ListParams) =>
    api.get<Paginated<DownloadCategory>>("/downloads/categories/", { params }),
  createCategory: (payload: Partial<DownloadCategory>) =>
    api.post<DownloadCategory>("/downloads/categories/", payload),
  updateCategory: (id: number, payload: Partial<DownloadCategory>) =>
    api.patch<DownloadCategory>(`/downloads/categories/${id}/`, payload),
  deleteCategory: (id: number) =>
    api.delete<void>(`/downloads/categories/${id}/`),

  listFiles: (params?: ListParams) =>
    api.get<Paginated<Download>>("/downloads/files/", { params }),

  /**
   * ★ The upload goes as multipart. `visibility` is one of three defined
   * values — there is no `'Yes'` to spell wrong.
   */
  share: (payload: SharePayload) => {
    const form = new FormData();
    form.append("title", payload.title);
    form.append("category", String(payload.category));
    form.append("file", payload.file);
    form.append("visibility", payload.visibility);
    for (const role of payload.roles ?? []) form.append("roles", String(role));
    for (const section of payload.classSections ?? []) {
      form.append("class_sections", String(section));
    }
    if (payload.note) form.append("note", payload.note);
    if (payload.availableFrom) form.append("available_from", payload.availableFrom);
    if (payload.availableUntil) form.append("available_until", payload.availableUntil);
    return api.post<Download>("/downloads/files/", form);
  },

  /** Stops the file being offered; the record of what was shared survives. */
  withdraw: (id: number) =>
    api.post<Download>(`/downloads/files/${id}/withdraw/`),

  /**
   * ★ The file is addressed by primary key and the server checks the caller.
   * Legacy read the filename out of `$this->uri->segment(7)` and checked
   * nothing at all.
   *
   * A plain link is right here: session cookies ride along, and the browser
   * handles the `Content-Disposition` itself.
   */
  fetchUrl: (id: number) => `${API_BASE_URL}/downloads/files/${id}/fetch/`,

  usage: (params?: ListParams) =>
    api.get<UsageReport>("/downloads/usage/", { params }),
  usageCsvUrl: (params?: ListParams) => csvUrl("/downloads/usage/", params),

  neverFetched: (params?: ListParams) =>
    api.get<NeverFetchedReport>("/downloads/never-fetched/", { params }),
  neverFetchedCsvUrl: (params?: ListParams) =>
    csvUrl("/downloads/never-fetched/", params),
};
