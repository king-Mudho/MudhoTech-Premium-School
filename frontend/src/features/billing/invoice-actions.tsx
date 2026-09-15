"use client";

/**
 * Per-invoice actions: apply a discount, or cancel the invoice.
 *
 * Both are `approve`-level acts. A cancelled invoice is a status, never a
 * delete — an invoice is financial history. Applying a discount records a
 * discount line against the invoice rather than editing its amount.
 */

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MoreHorizontal } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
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
  if (!canDiscount && !canCancel) return null;

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${invoice.number}`}>
            <MoreHorizontal className="size-4" aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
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
