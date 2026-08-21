import { API_BASE_URL, api } from "./client";
import type { Paginated } from "@/types/api";
import type {
  ChargeRouteResult,
  Route,
  RouteSummary,
  TransportAllocation,
  TransportCharge,
  TransportHistory,
  TransportRoll,
  UnchargedRiders,
  VehicleAssignment,
} from "@/types/transport";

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

export const transportService = {
  listRoutes: (params?: ListParams) =>
    api.get<Paginated<Route>>("/transport/routes/", { params }),
  createRoute: (payload: Partial<Route>) =>
    api.post<Route>("/transport/routes/", payload),
  updateRoute: (id: number, payload: Partial<Route>) =>
    api.patch<Route>(`/transport/routes/${id}/`, payload),

  listAssignments: (params?: ListParams) =>
    api.get<Paginated<VehicleAssignment>>("/transport/assignments/", { params }),
  assignVehicle: (payload: {
    route: number;
    vehicle: number;
    effective_from?: string;
    note?: string;
  }) => api.post<VehicleAssignment>("/transport/assignments/", payload),
  /** Keeps the fact that the bus served the route. */
  releaseVehicle: (id: number, payload: { effective_to?: string } = {}) =>
    api.post<VehicleAssignment>(`/transport/assignments/${id}/release/`, payload),

  listAllocations: (params?: ListParams) =>
    api.get<Paginated<TransportAllocation>>("/transport/allocations/", { params }),
  /** The fare is copied from the route unless one was agreed for this rider. */
  allocate: (payload: {
    learner: number;
    route: number;
    academic_year: number;
    started_on?: string;
    pickup_point?: string;
    fare?: string;
    note?: string;
  }) => api.post<TransportAllocation>("/transport/allocations/", payload),
  /** Writes `ended_on`; `started_on` is untouched. */
  endRide: (id: number, payload: { ended_on?: string; reason?: string } = {}) =>
    api.post<TransportAllocation>(`/transport/allocations/${id}/end/`, payload),
  changeRoute: (payload: {
    learner: number;
    to_route: number;
    moved_on?: string;
    reason?: string;
    pickup_point?: string;
  }) =>
    api.post<TransportAllocation>(
      "/transport/allocations/change-route/",
      payload
    ),

  /** An `approve` action — it raises money onto a fee invoice and posts it. */
  charge: (id: number, payload: { term: number; amount?: string }) =>
    api.post<TransportCharge>(`/transport/allocations/${id}/charge/`, payload),
  chargeRoute: (payload: { route: number; term: number }) =>
    api.post<ChargeRouteResult>("/transport/allocations/charge-route/", payload),

  /** Permissioned, and narrowed by `mine` for a class teacher. */
  roll: (params?: ListParams) =>
    api.get<TransportRoll>("/transport/roll/", { params }),
  rollCsvUrl: (params?: ListParams) => csvUrl("/transport/roll/", params),

  summary: (params?: ListParams) =>
    api.get<RouteSummary>("/transport/summary/", { params }),
  summaryCsvUrl: (params?: ListParams) => csvUrl("/transport/summary/", params),

  uncharged: (term: number) =>
    api.get<UnchargedRiders>("/transport/uncharged/", { params: { term } }),
  unchargedCsvUrl: (term: number) => csvUrl("/transport/uncharged/", { term }),

  history: (learner: number) =>
    api.get<TransportHistory>("/transport/history/", { params: { learner } }),
};
