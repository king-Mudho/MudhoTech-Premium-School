/**
 * Download Center.
 *
 * ★ `visibility` is a union of three defined values. Legacy held the access
 * decision in `is_public varchar(10)`, wrote `'Yes'` into it from a checkbox,
 * and read it back with `WHERE contents.is_public='yes'` — a comparison that
 * matched only because MySQL's default collation is case-insensitive.
 */

export type Visibility = "everyone" | "roles" | "classes";

export const VISIBILITIES: { value: Visibility; label: string; hint: string }[] = [
  {
    value: "everyone",
    label: "Everyone signed in",
    hint: "Any member of the school with a login.",
  },
  {
    value: "roles",
    label: "Chosen roles",
    hint: "Staff only, for example.",
  },
  {
    value: "classes",
    label: "Chosen classes",
    hint: "The learners enrolled in those class-sections.",
  },
];

export interface DownloadCategory {
  id: number;
  name: string;
  description: string;
  sequence: number;
  is_active: boolean;
  download_count: number;
}

export interface Download {
  id: number;
  title: string;
  category: number;
  category_name: string;
  visibility: Visibility;
  visibility_display: string;
  file: string;
  original_name: string;
  size_bytes: number;
  content_type: string;
  note: string;
  available_from: string | null;
  available_until: string | null;
  is_active: boolean;
  uploaded_by: number | null;
  uploaded_by_name: string | null;
  download_count: number;
  shared_with_roles: string[];
  shared_with_class_sections: string[];
  /** Derived from the dates and `is_active` — not a stored string. */
  is_available: boolean;
}

export interface UsageRow {
  download: number;
  title: string;
  category: string;
  visibility: Visibility;
  visibility_display: string;
  size_bytes: number;
  uploaded_by: string;
  shared_on: string;
  fetches: number;
  /** Distinct people, not fetches. */
  people: number;
  is_available: boolean;
}

export interface UsageReport {
  date_from: string | null;
  date_to: string | null;
  rows: UsageRow[];
  total: number;
  total_fetches: number;
}

export interface NeverFetchedRow {
  download: number;
  title: string;
  category: string;
  shared_on: string;
  days_since: number;
}

export interface NeverFetchedReport {
  rows: NeverFetchedRow[];
  total: number;
}

/** Matches `download_service.ALLOWED_EXTENSIONS`; the server is authoritative. */
export const ALLOWED_EXTENSIONS = [
  "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
  "txt", "csv", "rtf", "odt", "ods",
  "jpg", "jpeg", "png", "gif", "webp",
  "zip", "rar", "7z",
];

export const MAX_UPLOAD_BYTES = 25 * 1024 * 1024;

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
