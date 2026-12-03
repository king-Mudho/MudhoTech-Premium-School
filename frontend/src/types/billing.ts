/** Every monetary value is a decimal STRING. Never parse it into a number. */
export type Money = string;

export interface PaynowReviewItem {
  reference: string;
  learner: string;
  admission_no: string;
  amount: Money;
  currency: string;
  status: string;
  receipt: string | null;
  requires_review: boolean;
  review_reason?: "adverse_status" | "receipt_pending" | "provider_outcome_unknown" | "not_started";
  initiation_state?: string;
  initiation_started_at?: string | null;
  last_review_status: string | null;
  last_review_at: string | null;
  last_provider_reference: string | null;
}

export type InvoiceStatus =
  | "draft"
  | "issued"
  | "part_paid"
  | "paid"
  | "cancelled";

export type PaymentMethodCode =
  | "cash"
  | "bank_transfer"
  | "mobile_money"
  | "cheque"
  | "card";

export interface FeeType {
  id: number;
  category: number | null;
  category_name: string | null;
  name: string;
  code: string;
  description: string;
  is_active: boolean;
}

export interface FeeStructureLine {
  id: number;
  structure: number;
  fee_type: number;
  fee_type_name: string;
  amount: Money;
  due_on: string | null;
}

export interface FeeStructure {
  id: number;
  academic_year: number;
  academic_year_name: string;
  term: number;
  term_name: string;
  class_level: number | null;
  class_level_name: string | null;
  name: string;
  description: string;
  is_active: boolean;
  lines: FeeStructureLine[];
  total: Money;
}

export interface Discount {
  id: number;
  academic_year: number;
  name: string;
  code: string;
  kind: "fixed" | "percent";
  value: Money;
  description: string;
  is_active: boolean;
}

export interface InvoiceLine {
  id: number;
  fee_type: number;
  fee_type_name: string;
  description: string;
  amount: Money;
}

export interface InvoiceDiscount {
  id: number;
  discount: number;
  discount_name: string;
  amount: Money;
  note: string;
}

export interface Invoice {
  id: number;
  number: string;
  enrolment: number;
  learner_name: string;
  admission_no: string;
  class_section_label: string;
  academic_year: number;
  term: number;
  term_name: string;
  structure: number | null;
  issued_on: string;
  due_on: string | null;
  status: InvoiceStatus;
  note: string;
  subtotal: Money;
  discount_total: Money;
  total: Money;
  amount_paid: Money;
  balance: Money;
  lines: InvoiceLine[];
  discounts: InvoiceDiscount[];
}

export interface PaymentAllocation {
  id: number;
  revision: number;
  payment: number;
  invoice: number;
  invoice_number: string;
  term_name: string;
  amount: Money;
}

export interface Payment {
  id: number;
  number: string;
  learner: number;
  learner_name: string;
  admission_no: string;
  received_on: string;
  amount: Money;
  method: PaymentMethodCode;
  method_display: string;
  reference: string;
  note: string;
  received_by: number | null;
  received_by_name: string | null;
  allocations: PaymentAllocation[];
  allocated: Money;
  unallocated: Money;
}

export interface Receipt {
  number: string;
  learner: string;
  admission_no: string;
  received_on: string;
  amount: Money;
  tender_currency: string | null;
  tender_amount: Money | null;
  rate_applied: string | null;
  method: string;
  reference: string;
  received_by: string | null;
  allocations: { invoice: string; term: string; amount: Money }[];
  allocated: Money;
  unallocated: Money;
}

export interface OutstandingRow {
  invoice: number;
  number: string;
  learner: string;
  admission_no: string;
  class_section: string;
  term: string;
  total: Money;
  paid: Money;
  balance: Money;
  due_on: string | null;
}

export interface ReceiptException {
  id: number;
  number: string;
  learner: string;
  admission_no: string;
  received_on: string;
  amount: Money;
  allocated_total: Money;
  deleted_at: string | null;
  reasons: string[];
}

export interface AllocationHistoryItem {
  id: number;
  allocation_id: number;
  receipt: string;
  invoice: string;
  learner: string;
  admission_no: string;
  action: "created" | "changed" | "reversed";
  amount_before: Money | null;
  amount_after: Money | null;
  reason: string;
  actor: string | null;
  occurred_at: string;
}

export interface StatementRow {
  invoice: number;
  number: string;
  term: string;
  issued_on: string;
  due_on: string | null;
  subtotal: Money;
  discount_total: Money;
  total: Money;
  paid: Money;
  balance: Money;
  status: InvoiceStatus;
}

export interface Statement {
  learner: string;
  admission_no: string;
  invoices: StatementRow[];
  total_billed: Money;
  total_paid: Money;
  balance: Money;
  unallocated_credit: Money;
}

export const PAYMENT_METHODS: { value: PaymentMethodCode; label: string }[] = [
  { value: "cash", label: "Cash" },
  { value: "bank_transfer", label: "Bank transfer" },
  { value: "mobile_money", label: "Mobile money" },
  { value: "cheque", label: "Cheque" },
  { value: "card", label: "Card" },
];
