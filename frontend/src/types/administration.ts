/**
 * User administration and the security log.
 *
 * ★ MKS had no user administration screen, and `Staff_model::checkLogin()`
 * loaded only the first of a user's roles — so the second did nothing.
 */

import type { RoleSummary } from "./api";

export interface AdminUser {
  id: number;
  username: string;
  email: string | null;
  first_name: string;
  last_name: string;
  full_name: string;
  user_type: string;
  is_active: boolean;
  is_staff_member: boolean;
  is_superuser: boolean;
  is_locked: boolean;
  /** ★ An account that can sign in and do nothing. */
  has_no_roles: boolean;
  roles: RoleSummary[];
  role_names: string[];
  last_login: string | null;
  last_login_ip: string | null;
  failed_login_attempts: number;
  must_change_password: boolean;
  created_at: string;
}

export interface AccountSummary {
  total: number;
  active: number;
  inactive: number;
  locked: number;
  without_roles: number;
}

export type LoginOutcome =
  | "success"
  | "bad_credentials"
  | "inactive"
  | "locked";

export interface LoginEvent {
  id: number;
  user: number | null;
  username: string;
  outcome: LoginOutcome;
  outcome_display: string;
  succeeded: boolean;
  ip_address: string | null;
  user_agent: string;
  occurred_at: string;
}

export interface FailedAttemptRow {
  username: string;
  failures: number;
  last_at: string;
  /** False when the username never matched an account. */
  known_user: boolean;
}

export interface FailedAttempts {
  threshold: number;
  rows: FailedAttemptRow[];
  total: number;
}

export interface AuditEvent {
  id: number;
  action: string;
  action_display: string;
  actor: number | null;
  actor_label: string;
  target: number | null;
  target_label: string;
  summary: string;
  ip_address: string | null;
  occurred_at: string;
}

/**
 * Roles and the permission catalogue.
 *
 * ★ MKS had 47 controllers sharing one permission code and loaded only a
 * user's first role, so what a role could actually do was unknowable from the
 * screen. Here each role carries its resolved per-module actions.
 */

export interface RolePermission {
  id: number;
  module: number;
  module_code: string;
  can_view: boolean;
  can_add: boolean;
  can_change: boolean;
  can_delete: boolean;
  can_approve: boolean;
}

export interface Role {
  id: number;
  code: string;
  name: string;
  description: string;
  is_system: boolean;
  is_superuser_role: boolean;
  is_active: boolean;
  permissions: RolePermission[];
}

export interface PermissionModule {
  id: number;
  code: string;
  name: string;
  description: string;
  supports_approve: boolean;
  is_active: boolean;
}

export interface PermissionGroup {
  id: number;
  code: string;
  name: string;
  description: string;
  sequence: number;
  is_active: boolean;
  modules: PermissionModule[];
}
