/**
 * Permission helpers for conditional rendering.
 *
 * IMPORTANT: this is a UX convenience only. The backend re-checks every request.
 * Hiding a button here does not secure anything, and it must never be the only
 * thing standing between a user and an action.
 */

import type { PermissionAction, PermissionMap } from "@/types/api";

export function can(
  permissions: PermissionMap | undefined,
  moduleCode: string,
  action: PermissionAction = "view"
): boolean {
  if (!permissions) return false;
  return permissions[moduleCode]?.includes(action) ?? false;
}

/** True when the user has `action` on at least one of the given modules. */
export function canAny(
  permissions: PermissionMap | undefined,
  moduleCodes: string[],
  action: PermissionAction = "view"
): boolean {
  return moduleCodes.some((code) => can(permissions, code, action));
}

/** True when the user can see anything at all inside a permission group. */
export function canAnyInGroup(
  permissions: PermissionMap | undefined,
  groupCode: string,
  action: PermissionAction = "view"
): boolean {
  if (!permissions) return false;
  const prefix = `${groupCode}.`;
  return Object.entries(permissions).some(
    ([code, actions]) => code.startsWith(prefix) && actions.includes(action)
  );
}
