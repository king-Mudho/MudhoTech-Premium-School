import { api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  AccountSummary,
  AdminUser,
  AuditEvent,
  FailedAttempts,
  LoginEvent,
  PermissionGroup,
  Role,
} from "@/types/administration";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const administrationService = {
  listUsers: (params?: ListParams) =>
    api.get<Paginated<AdminUser>>("/auth/users/", { params }),
  summary: () => api.get<AccountSummary>("/auth/users/summary/"),

  createUser: (payload: {
    username: string;
    email?: string;
    first_name?: string;
    last_name?: string;
    user_type?: string;
    roles?: number[];
    password?: string;
  }) => api.post<AdminUser>("/auth/users/create/", payload),

  /** ★ Every role, not just the first — legacy loaded `$roles[0]` alone. */
  setRoles: (id: number, roles: number[]) =>
    api.post<AdminUser>(`/auth/users/${id}/roles/`, { roles }),

  /** A user is deactivated, never deleted: their name is on real records. */
  deactivate: (id: number, reason?: string) =>
    api.post<AdminUser>(`/auth/users/${id}/deactivate/`, { reason }),
  activate: (id: number) => api.post<AdminUser>(`/auth/users/${id}/activate/`),
  unlock: (id: number) => api.post<AdminUser>(`/auth/users/${id}/unlock/`),
  resetPassword: (id: number, password: string) =>
    api.post<AdminUser>(`/auth/users/${id}/reset-password/`, { password }),

  listLoginEvents: (params?: ListParams) =>
    api.get<Paginated<LoginEvent>>("/auth/login-events/", { params }),
  /** ★ Repeated failures — unanswerable in legacy, which logged only successes. */
  failedAttempts: (threshold = 3) =>
    api.get<FailedAttempts>("/auth/login-events/failed/", {
      params: { threshold },
    }),
  listAuditEvents: (params?: ListParams) =>
    api.get<Paginated<AuditEvent>>("/auth/audit-events/", { params }),

  /** ★ Every role with its resolved per-module actions — see RolesPage. */
  listRoles: (params?: ListParams) =>
    api.get<Paginated<Role>>("/auth/roles/", { params }),
  /** The permission catalogue: what a role *can* be granted, grouped. */
  listPermissionGroups: (params?: ListParams) =>
    api.get<Paginated<PermissionGroup>>("/auth/permission-groups/", { params }),
};
