import { api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  Department,
  Designation,
  StaffDetail,
  StaffListItem,
  StaffSummary,
} from "@/types/staff";

type ListParams = Record<string, string | number | boolean | undefined | null>;

export const staffService = {
  summary: () => api.get<StaffSummary>("/hr/summary/"),

  list: (params?: ListParams) =>
    api.get<Paginated<StaffListItem>>("/hr/staff/", { params }),
  get: (id: number) => api.get<StaffDetail>(`/hr/staff/${id}/`),
  onboard: (payload: Record<string, unknown>) =>
    api.post<StaffDetail>("/hr/staff/", payload),
  update: (id: number, payload: Record<string, unknown>) =>
    api.patch<StaffDetail>(`/hr/staff/${id}/`, payload),
  setActive: (id: number, is_active: boolean) =>
    api.post<StaffDetail>(`/hr/staff/${id}/set-active/`, { is_active }),
  setRoles: (id: number, role_codes: string[]) =>
    api.post<StaffDetail>(`/hr/staff/${id}/roles/`, { role_codes }),

  listDepartments: (params?: ListParams) =>
    api.get<Paginated<Department>>("/hr/departments/", { params }),
  createDepartment: (payload: { name: string; description?: string }) =>
    api.post<Department>("/hr/departments/", payload),
  deleteDepartment: (id: number) => api.delete<void>(`/hr/departments/${id}/`),

  listDesignations: (params?: ListParams) =>
    api.get<Paginated<Designation>>("/hr/designations/", { params }),
  createDesignation: (payload: { name: string; description?: string }) =>
    api.post<Designation>("/hr/designations/", payload),
  deleteDesignation: (id: number) => api.delete<void>(`/hr/designations/${id}/`),
};
