/**
 * Shared API types.
 *
 * These mirror the backend contract in docs/API_CONVENTIONS.md. The backend is
 * authoritative for every value here — the frontend renders, it never decides.
 */

/** The single error envelope every endpoint uses. */
export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, string[]>;
  };
}

/** Every list endpoint is paginated server-side. */
export interface Paginated<T> {
  count: number;
  page: number;
  page_size: number;
  total_pages: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export type PermissionAction = "view" | "add" | "change" | "delete" | "approve";

/** module code -> granted actions, e.g. { "billing.invoice": ["view", "add"] } */
export type PermissionMap = Record<string, PermissionAction[]>;

export type UserType = "staff" | "learner" | "guardian";

export interface RoleSummary {
  id: number;
  code: string;
  name: string;
  is_superuser_role: boolean;
}

export interface CurrentUser {
  id: number;
  username: string;
  email: string | null;
  first_name: string;
  last_name: string;
  full_name: string;
  phone: string;
  user_type: UserType;
  is_superuser: boolean;
  must_change_password: boolean;
  roles: RoleSummary[];
  permissions: PermissionMap;
}

export interface AcademicTerm {
  id: number;
  year: number;
  year_name: string;
  name: string;
  sequence: number;
  start_date: string;
  end_date: string;
  is_current: boolean;
}

export interface AcademicYear {
  id: number;
  name: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
  terms: AcademicTerm[];
}

export interface CurrentContext {
  school_name: string;
  academic_year: AcademicYear | null;
  academic_term: AcademicTerm | null;
}

export interface Currency {
  id: number;
  code: string;
  name: string;
  symbol: string;
  decimal_places: number;
  is_base: boolean;
  is_active: boolean;
}

export interface School {
  id: number;
  name: string;
  short_name: string;
  email: string;
  phone: string;
  address: string;
  website: string;
  motto: string;
  logo: string | null;
  base_currency: number | null;
  base_currency_code: string | null;
  timezone_name: string;
  date_format: string;
}

export interface SchoolLogo {
  /** PNG data URI, or null when the school has no logo. */
  logo: string | null;
  width_px: number | null;
  height_px: number | null;
}

export interface GradeBand {
  id: number;
  scale: number;
  name: string;
  description: string;
  /** Decimal as string — never parsed into a JS number. */
  mark_from: string;
  mark_to: string;
  points: string | null;
}

export interface GradeScale {
  id: number;
  name: string;
  description: string;
  is_default: boolean;
  is_active: boolean;
  bands: GradeBand[];
}

export interface NumberSequence {
  id: number;
  key: string;
  name: string;
  prefix: string;
  padding: number;
  next_value: number;
  next_number_preview: string;
}
