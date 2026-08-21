/** Inventory. Money is a decimal STRING; quantities are integers. */
import type { Money } from "./billing";

export type { Money };

export interface ItemCategory {
  id: number;
  name: string;
  description: string;
  is_active: boolean;
}

export interface Store {
  id: number;
  code: string;
  name: string;
  description: string;
  is_active: boolean;
}

export interface Item {
  id: number;
  code: string;
  name: string;
  category: number;
  category_name: string;
  unit: string;
  unit_cost: Money;
  reorder_level: number;
  description: string;
  is_active: boolean;
  /** Summed from movements — never a stored figure. */
  on_hand: number;
}

export type MovementKind =
  | "receipt"
  | "issue"
  | "return"
  | "adjustment_in"
  | "adjustment_out"
  | "transfer_in"
  | "transfer_out"
  | "write_off";

export interface StockMovement {
  id: number;
  item: number;
  item_code: string;
  item_name: string;
  store: number;
  store_name: string;
  kind: MovementKind;
  kind_display: string;
  quantity: number;
  /** Direction comes from the kind — legacy stored a `+`/`-` character. */
  signed_quantity: number;
  moved_on: string;
  supplier: number | null;
  unit_cost: Money;
  reference: string;
  note: string;
  issue: number | null;
}

export interface ItemIssue {
  id: number;
  item: number;
  item_code: string;
  item_name: string;
  store: number;
  store_name: string;
  issued_to: number;
  issued_to_name: string;
  quantity: number;
  issued_on: string;
  /** Null means a consumable that is not expected back. */
  due_on: string | null;
  returned_on: string | null;
  returned_quantity: number;
  note: string;
  /** Derived from quantities — there is no flag to invert. */
  is_outstanding: boolean;
  quantity_outstanding: number;
  days_overdue: number;
}

export interface StockRow {
  item: number;
  code: string;
  name: string;
  category: string;
  unit: string;
  on_hand: number;
  reorder_level: number;
  below_reorder: boolean;
  unit_cost: Money;
  value: Money;
}

export interface StockReport {
  as_of: string | null;
  store: number | null;
  rows: StockRow[];
  total_items: number;
  total_value: Money;
}

export interface LedgerRow {
  movement: number;
  date: string;
  kind: MovementKind;
  kind_display: string;
  store: string;
  quantity: number;
  reference: string;
  note: string;
  balance: number;
}

export interface MovementLedger {
  item: { id: number; code: string; name: string };
  date_from: string | null;
  date_to: string | null;
  opening: number;
  rows: LedgerRow[];
  closing: number;
}

export interface OutstandingIssueRow {
  issue: number;
  item: string;
  code: string;
  store: string;
  issued_to: string;
  issued_on: string;
  due_on: string | null;
  quantity: number;
  returned: number;
  outstanding: number;
  days_overdue: number;
}

export interface OutstandingIssues {
  as_of: string;
  rows: OutstandingIssueRow[];
  total_outstanding: number;
}

export const MOVEMENT_KIND_LABEL: Record<MovementKind, string> = {
  receipt: "Received",
  issue: "Issued out",
  return: "Returned to store",
  adjustment_in: "Adjustment — increase",
  adjustment_out: "Adjustment — decrease",
  transfer_in: "Transferred in",
  transfer_out: "Transferred out",
  write_off: "Written off",
};
