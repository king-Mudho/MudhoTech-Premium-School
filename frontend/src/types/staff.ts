import type { RoleSummary } from "./api";

export type ContractType = "permanent" | "probation" | "contract" | "casual";

export interface Department {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
  staff_count: number;
}

export interface Designation {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
  staff_count: number;
}

export interface StaffDocument {
  id: number;
  staff: number;
  document_type: string;
  title: string;
  file: string;
  created_at: string;
}

export interface StaffListItem {
  id: number;
  employee_id: string;
  full_name: string;
  /** The linked login account id, or null when none is provisioned. */
  user: number | null;
  username: string;
  email: string | null;
  contact_no: string;
  department_name: string | null;
  designation_name: string | null;
  role_names: string[];
  contract_type: ContractType;
  is_active: boolean;
}

export interface StaffDetail {
  id: number;
  employee_id: string;
  full_name: string;
  first_name: string;
  last_name: string;
  username: string;
  email: string | null;
  department: number | null;
  department_name: string | null;
  designation: number | null;
  designation_name: string | null;
  date_of_birth: string | null;
  gender: string;
  marital_status: string;
  qualification: string;
  work_experience: string;
  contact_no: string;
  emergency_contact_no: string;
  local_address: string;
  permanent_address: string;
  joined_on: string;
  left_on: string | null;
  contract_type: ContractType;
  photo: string | null;
  note: string;
  is_active: boolean;
  roles: RoleSummary[];
  documents: StaffDocument[];
}

export interface StaffSummary {
  total: number;
  active: number;
  inactive: number;
  departments: number;
  designations: number;
}
