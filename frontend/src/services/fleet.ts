import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  CostCentre,
  CostCentreAnalysis,
  OdometerReading,
  Vehicle,
  VehicleExpenses,
} from "@/types/fleet";

type ListParams = Record<string, string | number | boolean | undefined | null>;

/** `export=csv`, not `format=csv` — DRF reserves `format`. */
function csvUrl(path: string, params?: ListParams) {
  const url = new URL(`${API_BASE_URL}${path}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  }
  url.searchParams.set("export", "csv");
  return url.toString();
}

export const fleetService = {
  listVehicles: (params?: ListParams) =>
    api.get<Paginated<Vehicle>>("/fleet/vehicles/", { params }),
  registerVehicle: (payload: Record<string, unknown>) =>
    api.post<Vehicle>("/fleet/vehicles/", payload),
  updateVehicle: (id: number, payload: Partial<Vehicle>) =>
    api.patch<Vehicle>(`/fleet/vehicles/${id}/`, payload),
  /** Never deleted — its costs are history. */
  retireVehicle: (id: number, status: "off_road" | "disposed" = "disposed") =>
    api.post<Vehicle>(`/fleet/vehicles/${id}/retire/`, { status }),

  listReadings: (params?: ListParams) =>
    api.get<Paginated<OdometerReading>>("/fleet/readings/", { params }),
  recordReading: (payload: {
    vehicle: number;
    read_on: string;
    kilometres: number;
    note?: string;
  }) => api.post<OdometerReading>("/fleet/readings/", payload),

  /** Attributed vehicle spend only — never the whole cash book. */
  expenses: (params?: ListParams) =>
    api.get<VehicleExpenses>("/fleet/expenses/", { params }),
  expensesCsvUrl: (params?: ListParams) => csvUrl("/fleet/expenses/", params),

  vehicleExpenses: (id: number, params?: ListParams) =>
    api.get<Record<string, unknown>>(`/fleet/vehicles/${id}/expenses/`, { params }),
  vehicleExpensesCsvUrl: (id: number, params?: ListParams) =>
    csvUrl(`/fleet/vehicles/${id}/expenses/`, params),

  listCostCentres: (params?: ListParams) =>
    api.get<Paginated<CostCentre>>("/fleet/cost-centres/", { params }),
  createCostCentre: (payload: Partial<CostCentre>) =>
    api.post<CostCentre>("/fleet/cost-centres/", payload),

  /** The general report — vehicles, departments, projects, any dimension. */
  analysis: (params?: ListParams) =>
    api.get<CostCentreAnalysis>("/fleet/cost-centre-analysis/", { params }),
  analysisCsvUrl: (params?: ListParams) =>
    csvUrl("/fleet/cost-centre-analysis/", params),
};
