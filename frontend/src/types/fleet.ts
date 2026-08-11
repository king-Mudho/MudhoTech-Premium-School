/** The fleet, and spend attributed to it. Money is a decimal STRING. */
import type { Money } from "./billing";

export type { Money };

export type CostCentreKind =
  | "vehicle"
  | "department"
  | "project"
  | "location"
  | "other";

export interface CostCentre {
  id: number;
  code: string;
  name: string;
  kind: CostCentreKind;
  description: string;
  is_active: boolean;
}

export type VehicleStatus = "active" | "off_road" | "disposed";

export interface Vehicle {
  id: number;
  registration: string;
  make: string;
  model: string;
  manufacture_year: number | null;
  driver: number | null;
  driver_name: string | null;
  asset: number | null;
  asset_code: string | null;
  /** Created with the vehicle — never chosen by hand. */
  cost_centre: number;
  cost_centre_code: string;
  capacity: number | null;
  status: VehicleStatus;
  note: string;
}

export interface OdometerReading {
  id: number;
  vehicle: number;
  read_on: string;
  kilometres: number;
  note: string;
}

export interface VehicleExpenseRow {
  vehicle: number;
  registration: string;
  description: string;
  status: VehicleStatus;
  spend: Money;
  /** Null when there are fewer than two readings in the window. */
  kilometres: number | null;
  cost_per_km: Money | null;
}

export interface VehicleExpenses {
  date_from: string | null;
  date_to: string | null;
  rows: VehicleExpenseRow[];
  total: Money;
}

export interface CostCentreAnalysisRow {
  cost_centre: number;
  code: string;
  name: string;
  kind: CostCentreKind;
  debit: Money;
  credit: Money;
  /** Debits less credits — net spend. */
  net: Money;
}

export interface CostCentreAnalysis {
  date_from: string | null;
  date_to: string | null;
  kind: CostCentreKind | null;
  rows: CostCentreAnalysisRow[];
  total_debit: Money;
  total_credit: Money;
  total_net: Money;
}

export const VEHICLE_STATUS_LABEL: Record<VehicleStatus, string> = {
  active: "Active",
  off_road: "Off road",
  disposed: "Disposed",
};

export const COST_CENTRE_KIND_LABEL: Record<CostCentreKind, string> = {
  vehicle: "Vehicle",
  department: "Department",
  project: "Project",
  location: "Location",
  other: "Other",
};
