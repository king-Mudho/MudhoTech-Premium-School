"use client";

/**
 * Session state for the whole app.
 *
 * The backend session cookie is the source of truth; this provider only mirrors
 * it. `permissions` comes straight from /auth/me/ and drives what the navigation
 * renders — the backend still authorises every request independently.
 */

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useState } from "react";

import { authService } from "@/services/auth";
import { ApiError, ensureCsrfToken } from "@/services/client";
import { can as canFn, canAnyInGroup as canAnyInGroupFn } from "@/lib/permissions";
import type { CurrentUser, PermissionAction } from "@/types/api";

interface AuthContextValue {
  user: CurrentUser | null;
  isLoading: boolean;
  sessionError: boolean;
  explicitlyLoggedOut: boolean;
  login: (username: string, password: string) => Promise<CurrentUser>;
  logout: () => Promise<void>;
  refresh: () => Promise<unknown>;
  can: (moduleCode: string, action?: PermissionAction) => boolean;
  canAnyInGroup: (groupCode: string, action?: PermissionAction) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const CURRENT_USER_KEY = ["auth", "me"] as const;

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient();
  const [explicitlyLoggedOut, setExplicitlyLoggedOut] = useState(false);

  const { data, isLoading, isError } = useQuery({
    queryKey: CURRENT_USER_KEY,
    queryFn: async () => {
      try {
        return await authService.me();
      } catch (error) {
        // Not signed in is a normal state, not an error to surface.
        if (error instanceof ApiError && (error.isUnauthenticated || error.isForbidden)) {
          return null;
        }
        throw error;
      }
    },
    staleTime: 60_000,
  });

  const user = data ?? null;

  const login = useCallback(
    async (username: string, password: string) => {
      await ensureCsrfToken();
      const nextUser = await authService.login(username, password);
      setExplicitlyLoggedOut(false);
      queryClient.setQueryData(CURRENT_USER_KEY, nextUser);
      return nextUser;
    },
    [queryClient]
  );

  const logout = useCallback(async () => {
    try {
      await authService.logout();
    } catch (error) {
      // An already-expired session has been signed out by the server. Other
      // failures must remain visible, because the session may still be valid.
      if (!(error instanceof ApiError && error.isUnauthenticated)) throw error;
    }
    setExplicitlyLoggedOut(true);
    queryClient.setQueryData(CURRENT_USER_KEY, null);
    queryClient.clear();
  }, [queryClient]);

  const refresh = useCallback(
    () => queryClient.invalidateQueries({ queryKey: CURRENT_USER_KEY }),
    [queryClient]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      sessionError: isError,
      explicitlyLoggedOut,
      login,
      logout,
      refresh,
      can: (moduleCode, action = "view") =>
        canFn(user?.permissions, moduleCode, action),
      canAnyInGroup: (groupCode, action = "view") =>
        canAnyInGroupFn(user?.permissions, groupCode, action),
    }),
    [user, isLoading, isError, explicitlyLoggedOut, login, logout, refresh]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>.");
  return ctx;
}
