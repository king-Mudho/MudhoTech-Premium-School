"use client";

/**
 * Per-invoice actions: apply a discount, or cancel the invoice.
 *
 * Both are `approve`-level acts. A cancelled invoice is a status, never a
 * delete — an invoice is financial history. Applying a discount records a
 * discount line against the invoice rather than editing its amount.
 */

import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MoreHorizontal } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { MoneyDisplay } from "@/components/shared/money";
import { PrintDocumentHeader } from "@/components/shared/print-document-header";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAuth } from "@/providers/auth-provider";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";
import type { Invoice } from "@/types/billing";

function apiMessage(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export function InvoiceActions({ invoice }: { invoice: Invoice }) {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canDiscount = can("billing.discount", "approve");
  const canCancel = can("billing.invoice", "approve");

  const [discountOpen, setDiscountOpen] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [discount, setDiscount] = useState("");
  const [printing, setPrinting] = useState(false);
  useEffect(() => {
    const clear = () => setPrinting(false);
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, []);

  const discounts = useQuery({
    queryKey: ["billing", "discounts"],
    queryFn: () => billingService.listDiscounts({ page_size: 200, is_active: true }),
    enabled: discountOpen,
  });

  const apply = useMutation({
    mutationFn: () => billingService.applyDiscount(invoice.id, Number(discount)),
    onSuccess: () => {
      toast.success("Discount applied.");
      void queryClient.invalidateQueries({ queryKey: ["billing"] });
      setDiscountOpen(false);
      setDiscount("");
    },
    onError: (error) =>
      toast.error(apiMessage(error, "Could not apply the discount.")),
  });

  const cancel = useMutation({
    mutationFn: () => billingService.cancelInvoice(invoice.id),
    onSuccess: () => {
      toast.success(`${invoice.number} cancelled.`);
      void queryClient.invalidateQueries({ queryKey: ["billing"] });
      setCancelOpen(false);
    },
    onError: (error) =>
      toast.error(apiMessage(error, "Could not cancel the invoice.")),
  });

  const terminal = invoice.status === "cancelled" || invoice.status === "paid";

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${invoice.number}`}>
            <MoreHorizontal className="size-4" aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => { flushSync(() => setPrinting(true)); window.print(); }}>
            Print invoice
          </DropdownMenuItem>
          {canDiscount || canCancel ? <DropdownMenuSeparator /> : null}
          {canDiscount ? (
            <DropdownMenuItem
              disabled={terminal}
              onSelect={() => setDiscountOpen(true)}
            >
              Apply discount
            </DropdownMenuItem>
          ) : null}
          {canDiscount && canCancel ? <DropdownMenuSeparator /> : null}
          {canCancel ? (
            <DropdownMenuItem
              variant="destructive"
              disabled={invoice.status === "cancelled"}
              onSelect={() => setCancelOpen(true)}
            >
              Cancel invoice
            </DropdownMenuItem>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>

      {printing ? (
        <article className="print-region hidden bg-white p-8 text-black print:block">
          <PrintDocumentHeader eyebrow="School fees" title="Invoice" number={invoice.number} />
          <div className="my-6 grid grid-cols-2 gap-6 text-sm">
            <div><p className="text-xs font-bold uppercase tracking-wider text-slate-500">Learner</p><p className="mt-1 font-semibold">{invoice.learner_name}</p><p>Admission: {invoice.admission_no}</p><p>Class: {invoice.class_section_label} · Term: {invoice.term_name}</p></div>
            <div><p className="text-xs font-bold uppercase tracking-wider text-slate-500">Invoice details</p><p className="mt-1">Status: {invoice.status.replace("_", " ")}</p><p>Issued: {invoice.issued_on}</p><p>Due: {invoice.due_on ?? "—"}</p></div>
          </div>
          <p className="mb-2 text-sm">Amounts in the school&apos;s base currency.</p>
          <table className="w-full text-sm"><thead><tr className="border-b-2 border-slate-300 text-left"><th className="py-2">Description</th><th className="py-2 text-right">Amount</th></tr></thead><tbody>
            {invoice.lines.map((line) => <tr key={line.id} className="border-b"><td className="py-2">{line.description || line.fee_type_name}</td><td className="py-2 text-right"><MoneyDisplay amount={line.amount} currency="" /></td></tr>)}
          </tbody></table>
          <dl className="ml-auto mt-6 max-w-xs space-y-2 text-sm">
            {([["Subtotal", invoice.subtotal], ["Discount", invoice.discount_total], ["Total", invoice.total], ["Paid", invoice.amount_paid], ["Balance", invoice.balance]] as const).map(([label, amount]) => <div key={label} className={`flex justify-between gap-4 ${label === "Balance" ? "border-t-2 border-[#0466c1] pt-2 text-base font-bold" : ""}`}><dt>{label}</dt><dd><MoneyDisplay amount={amount} currency="" /></dd></div>)}
          </dl>
          {invoice.note ? <p className="mt-6 whitespace-pre-wrap text-sm">{invoice.note}</p> : null}
        </article>
      ) : null}

      <Dialog open={discountOpen} onOpenChange={setDiscountOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Apply a discount to {invoice.number}</DialogTitle>
            <DialogDescription>
              The discount is recorded as its own line. The invoice total is
              recomputed on the server.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="inv-discount">Discount</Label>
            <Select value={discount} onValueChange={setDiscount}>
              <SelectTrigger id="inv-discount">
                <SelectValue placeholder="Select a discount" />
              </SelectTrigger>
              <SelectContent>
                {discounts.data?.results.map((d) => (
                  <SelectItem key={d.id} value={String(d.id)}>
                    {d.name} · {d.kind === "percent" ? `${d.value}%` : d.value}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {(discounts.data?.results.length ?? 0) === 0 && !discounts.isLoading ? (
              <p className="text-xs text-muted-foreground">
                No discounts defined. Add some from Fee Structure → Discounts.
              </p>
            ) : null}
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setDiscountOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={!discount || apply.isPending}
              onClick={() => apply.mutate()}
            >
              {apply.isPending ? "Applying…" : "Apply"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={cancelOpen} onOpenChange={setCancelOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Cancel {invoice.number}?</DialogTitle>
            <DialogDescription>
              The invoice stays on record as cancelled. Payments already
              allocated to it are not affected.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCancelOpen(false)}>
              Keep it
            </Button>
            <Button
              variant="destructive"
              disabled={cancel.isPending}
              onClick={() => cancel.mutate()}
            >
              {cancel.isPending ? "Cancelling…" : "Cancel invoice"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
