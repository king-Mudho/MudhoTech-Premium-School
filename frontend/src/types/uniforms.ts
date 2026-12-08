/** Uniforms. Money is a decimal STRING; quantities are integers. */
import type { Money } from "./billing";

export type { Money };

export interface UniformProduct {
  id: number;
  code: string;
  name: string;
  description: string;
  is_active: boolean;
  variant_count: number;
}

export type UniformGender = "any" | "boy" | "girl";

export interface UniformVariant {
  id: number;
  product: number;
  product_code: string;
  product_name: string;
  /** The `inventory.Item` that holds the stock — a variant keeps none of its own. */
  item: number;
  item_code: string;
  size: string;
  colour: string;
  style: string;
  gender: UniformGender;
  selling_price: Money;
  /** Lives on the stock item; a different number from the price. */
  unit_cost: Money;
  reorder_level: number;
  is_active: boolean;
  label: string;
  on_hand: number;
}

export interface UniformSaleLine {
  id: number;
  sale: number;
  variant: number;
  variant_label: string;
  item_code: string;
  quantity: number;
  /** Copied at the time of sale, so a later price change cannot restate it. */
  unit_price: Money;
  discount_amount: Money;
  /** (quantity x unit_price) - discount. Legacy never multiplied by quantity. */
  line_total: Money;
  unit_cost: Money;
}

export type SaleStatus = "draft" | "completed" | "voided";

export interface UniformSale {
  id: number;
  number: string;
  learner: number | null;
  learner_name: string | null;
  customer_name: string;
  store: number;
  store_name: string;
  sold_on: string;
  status: SaleStatus;
  status_display: string;
  subtotal: Money;
  discount_total: Money;
  total: Money;
  /** What the customer handed over — not the total, which legacy conflated. */
  amount_tendered: Money;
  amount_paid: Money;
  /** total - paid. */
  balance: Money;
  /** tendered - total. Legacy stored the unit price minus a literal zero. */
  change_due: Money;
  payment_method: string;
  note: string;
  sold_by: number | null;
  sold_by_name: string | null;
  journal_entry: number | null;
  lines: UniformSaleLine[];
}

export interface SaleAllocation {
  id: number;
  payment: number;
  sale: number;
  sale_number: string;
  amount: Money;
}

export interface UniformPayment {
  id: number;
  number: string;
  learner: number;
  learner_name: string;
  received_on: string;
  amount: Money;
  method: string;
  reference: string;
  note: string;
  received_by: number | null;
  journal_entry: number | null;
  allocations: SaleAllocation[];
  unallocated: Money;
}

export interface UniformStockRow {
  variant: number;
  code: string;
  product: string;
  size: string;
  colour: string;
  style: string;
  gender: string;
  on_hand: number;
  reorder_level: number;
  below_reorder: boolean;
  unit_cost: Money;
  selling_price: Money;
  value_at_cost: Money;
  value_at_retail: Money;
}

export interface UniformStockReport {
  as_of: string | null;
  rows: UniformStockRow[];
  total_at_cost: Money;
  total_at_retail: Money;
}

export interface UniformStatementRow {
  date: string;
  kind: "sale" | "payment";
  reference: string;
  description: string;
  amount: Money;
  balance: Money;
}

export interface UniformStatement {
  learner: { id: number; name: string };
  date_from: string | null;
  date_to: string | null;
  /** Owed before `date_from`; zero when the statement starts at the beginning. */
  opening_balance: Money;
  rows: UniformStatementRow[];
  closing_balance: Money;
}

export interface UniformSalesReportRow {
  sale: number;
  number: string;
  date: string;
  customer: string;
  units: number;
  total: Money;
  cost: Money;
  /** The figure legacy could not produce: no sale line carried a cost. */
  margin: Money;
  paid: Money;
  balance: Money;
}

export interface UniformSalesReport {
  date_from: string | null;
  date_to: string | null;
  rows: UniformSalesReportRow[];
  total_revenue: Money;
  total_cost: Money;
  total_margin: Money;
}

export const PAYMENT_METHODS = [
  { value: "cash", label: "Cash" },
  { value: "bank", label: "Bank transfer" },
  { value: "ecocash", label: "EcoCash" },
  { value: "card", label: "Card" },
] as const;
