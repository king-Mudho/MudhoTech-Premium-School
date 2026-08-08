import { api } from "./client";
import type { CurrentUser } from "@/types/api";

export const authService = {
  login: (username: string, password: string) =>
    api.post<CurrentUser>("/auth/login/", { username, password }),

  logout: () => api.post<void>("/auth/logout/"),

  me: () => api.get<CurrentUser>("/auth/me/"),

  changePassword: (current_password: string, new_password: string) =>
    api.post<void>("/auth/password/change/", { current_password, new_password }),

  requestPasswordReset: (username_or_email: string) =>
    api.post<{ detail: string }>("/auth/password/reset/", { username_or_email }),

  confirmPasswordReset: (token: string, new_password: string) =>
    api.post<void>("/auth/password/reset/confirm/", { token, new_password }),
};
