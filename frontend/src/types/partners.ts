/** Customers and suppliers. Money is a decimal STRING; the browser never computes. */
import type { Money } from "./billing";

export type { Money };

export interface Partner {
  id: number;
  code: string;
  name: string;
  is_customer: boolean;
  is_supplier: boolean;
  email: string;
  phone: string;
  address: string;
  tax_number: string;
  payment_terms_days: number;
  currency: number | null;
  note: string;
  is_active: boolean;
}

export type InvoiceKind = "sales" | "purchase";

export type PartnerInvoiceStatus =
  | "draft"
  | "issued"
  | "part_paid"
  | "paid"
  | "cancelled";

export interface PartnerInvoiceLine {
  id: number;
  description: string;
  quantity: string;
  unit_price: Money;
  discount_percent: string;
  /** quantity x unit_price, before discount. */
  gross: Money;
  discount_amount: Money;
  line_total: Money;
  sequence: number;
}

export interface PartnerInvoice {
  id: number;
  number: string;
  kind: InvoiceKind;
  partner: number;
  partner_name: string;
  partner_code: string;
  partner_reference: string;
  invoice_date: string;
  due_date: string | null;
  currency: number | null;
  description: string;
  status: PartnerInvoiceStatus;
  subtotal: Money;
  discount_total: Money;
  total: Money;
  amount_paid: Money;
  balance: Money;
  account: number | null;
  journal_entry: number | null;
  journal_entry_number: string | null;
  lines: PartnerInvoiceLine[];
}

export type SettlementKind = "receipt" | "payment";

export interface SettlementAllocation {
  id: number;
  invoice: number;
  invoice_number: string;
  amount: Money;
}

export interface PartnerSettlement {
  id: number;
  number: string;
  kind: SettlementKind;
  partner: number;
  partner_name: string;
  settled_on: string;
  amount: Money;
  method: string;
  reference: string;
  note: string;
  allocations: SettlementAllocation[];
  allocated: Money;
  unallocated: Money;
  journal_entry: number | null;
  journal_entry_number: string | null;
}

/** The server-computed line total. The browser never derives this. */
export interface LinePreview {
  quantity: string;
  unit_price: Money;
  discount_percent: string;
  gross: Money;
  discount_amount: Money;
  line_total: Money;
}

export type AgeBucket = "current" | "1-30" | "31-60" | "61-90" | "90+";

export interface OutstandingRow {
  invoice: number;
  number: string;
  kind: InvoiceKind;
  partner: string;
  invoice_date: string;
  due_date: string | null;
  total: Money;
  paid: Money;
  balance: Money;
  days_overdue: number;
  bucket: AgeBucket;
}

export interface Outstanding {
  as_of: string;
  kind: InvoiceKind | null;
  rows: OutstandingRow[];
  total: Money;
}

export interface StatementRow {
  date: string;
  kind: string;
  reference: string;
  description: string;
  amount: Money;
  balance: Money;
  status: string;
}

export interface PartnerStatement {
  partner: { id: number; code: string; name: string };
  date_from: string | null;
  date_to: string | null;
  rows: StatementRow[];
  closing_balance: Money;
}

export const INVOICE_KIND_LABEL: Record<InvoiceKind, string> = {
  sales: "Sales invoice",
  purchase: "Purchase invoice",
};

export const PARTNER_INVOICE_STATUS_LABEL: Record<PartnerInvoiceStatus, string> = {
  draft: "Draft",
  issued: "Issued",
  part_paid: "Part paid",
  paid: "Paid",
  cancelled: "Cancelled",
};
