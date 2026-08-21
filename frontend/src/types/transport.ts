/** Transport. Money is a decimal STRING; counts are integers. */
import type { Money } from "./billing";

export type { Money };

export interface Route {
  id: number;
  code: string;
  title: string;
  /** Legacy's `transport_route.fare float(10,2)`. */
  fare: Money;
  distance_km: number;
  note: string;
  is_active: boolean;
  rider_count: number;
  /** Counted from the assignments — legacy's `no_of_vehicle` was a stored int. */
  vehicle_count: number;
}

export interface VehicleAssignment {
  id: number;
  route: number;
  route_title: string;
  /** A `fleet.Vehicle` from module 12, not a second vehicle register. */
  vehicle: number;
  registration: string;
  driver_name: string | null;
  effective_from: string;
  /** Legacy's `vehicle_routes` had no end date at all. */
  effective_to: string | null;
  note: string;
  is_current: boolean;
}

export interface TransportCharge {
  id: number;
  allocation: number;
  term: number;
  term_name: string;
  invoice_line: number;
  invoice_number: string;
  amount: Money;
}

export interface TransportAllocation {
  id: number;
  learner: number;
  learner_name: string;
  admission_no: string;
  route: number;
  route_title: string;
  academic_year: number;
  academic_year_name: string;
  /** Copied when the learner joins, so a later fare change cannot restate it. */
  fare: Money;
  pickup_point: string;
  started_on: string;
  /** Its own field. Ending never overwrites `started_on`. */
  ended_on: string | null;
  end_reason: string;
  note: string;
  /** Derived from the dates — there is no flag. */
  is_current: boolean;
  charges: TransportCharge[];
}

export interface TransportRollRow {
  allocation: number;
  learner: number;
  admission_no: string;
  name: string;
  route: string;
  pickup_point: string;
  started_on: string;
  fare: Money;
  vehicles: string;
}

export interface TransportRoll {
  as_of: string | null;
  rows: TransportRollRow[];
  total_riders: number;
  total_fare: Money;
}

export interface RouteSummaryRow {
  route: number;
  code: string;
  title: string;
  fare: Money;
  distance_km: number;
  riders: number;
  vehicles: number;
  fare_total: Money;
}

export interface RouteSummary {
  as_of: string | null;
  rows: RouteSummaryRow[];
  total_riders: number;
  total_fare: Money;
}

export interface UnchargedRiderRow {
  allocation: number;
  admission_no: string;
  name: string;
  route: string;
  fare: Money;
}

export interface UnchargedRiders {
  term: string;
  rows: UnchargedRiderRow[];
  total_uncharged: number;
  total_fare: Money;
}

export interface TransportHistoryRow {
  allocation: number;
  route: string;
  academic_year: string;
  pickup_point: string;
  started_on: string;
  ended_on: string | null;
  end_reason: string;
  fare: Money;
  is_current: boolean;
  terms_charged: string[];
}

export interface TransportHistory {
  learner: { id: number; name: string };
  rows: TransportHistoryRow[];
}

export interface ChargeRouteResult {
  charged: number;
  skipped: { learner: string; code: string; reason: string }[];
}
