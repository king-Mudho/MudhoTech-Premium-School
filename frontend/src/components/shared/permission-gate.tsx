"use client";

/**
 * Conditional rendering by permission.
 *
 * UX only. The backend authorises every request regardless of what this renders.
 */

import { useAuth } from "@/providers/auth-provider";
import type { PermissionAction } from "@/types/api";

export function PermissionGate({
  module,
  action = "view",
  fallback = null,
  children,
}: {
  module: string;
  action?: PermissionAction;
  fallback?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { can } = useAuth();
  return <>{can(module, action) ? children : fallback}</>;
}
