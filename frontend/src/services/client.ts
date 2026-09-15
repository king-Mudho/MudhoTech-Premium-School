/**
 * The single HTTP client every feature module calls through.
 *
 * Design notes (docs/MASTER_BLUEPRINT.md §7.2, §12):
 * - Session-cookie auth. `credentials: "include"` on every request.
 * - Django CSRF: read the cookie, send X-CSRFToken on unsafe methods.
 * - Errors are thrown as ApiError carrying the backend's structured envelope,
 *   so callers get field-level details instead of parsing HTML.
 * - A 401/403 is a real status code, not a redirect to an HTML page. The legacy
 *   system answered denials with 302 -> HTML 200, which a fetch() client cannot
 *   distinguish from success.
 *
 * ★ The API host must be the **same site** as the app. The session cookie is
 *   `SameSite=Lax`, so it is neither stored nor sent when the API is on a
 *   different site — and `localhost` and `127.0.0.1` are different sites. The
 *   app runs on `localhost:3000`, so the API default is `localhost:8000`.
 *   Pointing this at `127.0.0.1` silently breaks every session after login.
 */

import type { ApiErrorBody } from "@/types/api";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details?: Record<string, string[]>;

  constructor(status: number, body: ApiErrorBody | null, fallback: string) {
    super(body?.error?.message ?? fallback);
    this.name = "ApiError";
    this.status = status;
    this.code = body?.error?.code ?? "error";
    this.details = body?.error?.details;
  }

  /** True when the session is missing or expired. */
  get isUnauthenticated() {
    return this.status === 401 || this.code === "not_authenticated";
  }

  get isForbidden() {
    return this.status === 403 && !this.isUnauthenticated;
  }

  get isValidation() {
    return this.status === 400 && this.code === "validation_error";
  }

  /** First message for a given field, for form binding. */
  fieldError(field: string): string | undefined {
    return this.details?.[field]?.[0];
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(
    new RegExp(`(?:^|;\\s*)${name}=([^;]*)`)
  );
  return match ? decodeURIComponent(match[1]) : null;
}

/** Django only sets the CSRF cookie once asked. Safe to call repeatedly. */
export async function ensureCsrfToken(): Promise<string | null> {
  const existing = readCookie("csrftoken");
  if (existing) return existing;
  await fetch(`${API_BASE_URL}/auth/csrf/`, { credentials: "include" });
  return readCookie("csrftoken");
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  /** Query params appended to the path. */
  params?: Record<string, string | number | boolean | undefined | null>;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, params, headers, method = "GET", ...rest } = options;

  const url = new URL(`${API_BASE_URL}${path}`);
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    }
  }

  const finalHeaders = new Headers(headers);
  if (body !== undefined && !(body instanceof FormData)) {
    finalHeaders.set("Content-Type", "application/json");
  }

  if (UNSAFE_METHODS.has(method.toUpperCase())) {
    const token = await ensureCsrfToken();
    if (token) finalHeaders.set("X-CSRFToken", token);
  }

  const response = await fetch(url.toString(), {
    ...rest,
    method,
    headers: finalHeaders,
    credentials: "include",
    body:
      body === undefined
        ? undefined
        : body instanceof FormData
          ? body
          : JSON.stringify(body),
  });

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    throw new ApiError(
      response.status,
      parsed as ApiErrorBody | null,
      response.statusText || "Request failed"
    );
  }

  return parsed as T;
}

export const api = {
  get: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "GET" }),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "POST", body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PATCH", body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "PUT", body }),
  delete: <T>(path: string, options?: RequestOptions) =>
    request<T>(path, { ...options, method: "DELETE" }),
};
