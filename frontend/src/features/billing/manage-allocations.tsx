"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { MoneyDisplay } from "@/components/shared/money";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/providers/auth-provider";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";
import type { Payment, PaymentAllocation } from "@/types/billing";

export function ManageAllocations({ payment }: { payment: Payment }) {
  const { can } = useAuth();
  const client = useQueryClient();
  const canChange = can("billing.payment", "change");
  const canReverse = can("billing.payment", "delete");
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<PaymentAllocation | null>(null);
  const [mode, setMode] = useState<"change" | "reverse">("change");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const correction = useMutation({
    mutationFn: async () => {
      if (!selected) throw new Error("Select an allocation.");
      if (mode === "change") return billingService.changeAllocation(selected.id, { amount: amount.trim(), reason: reason.trim(), expected_revision: selected.revision });
      return billingService.reverseAllocation(selected.id, { reason: reason.trim(), expected_revision: selected.revision });
    },
    onSuccess: () => { toast.success(mode === "change" ? "Allocation request completed." : "Allocation reversed and recorded."); void client.invalidateQueries({ queryKey: ["billing"] }); setOpen(false); setSelected(null); },
    onError: (error) => { if (error instanceof ApiError && (error.code === "allocation_changed" || error.status === 404)) { void client.invalidateQueries({ queryKey: ["billing"] }); setOpen(false); setSelected(null); } toast.error(error instanceof ApiError ? error.message : "Could not update the allocation."); },
  });
  if ((!canChange && !canReverse) || !payment.allocations.length) return null;
  return <>
    <Button variant="outline" size="sm" onClick={() => { setSelected(null); setReason(""); setOpen(true); }}>Manage allocations</Button>
    <Dialog open={open} onOpenChange={(value) => { if (!correction.isPending) setOpen(value); }}>
      <DialogContent><DialogHeader><DialogTitle>Manage allocations · {payment.number}</DialogTitle><DialogDescription>Choose an allocation and record the reason. Reversing returns the amount to receipt credit; it does not issue a refund.</DialogDescription></DialogHeader>
        {!selected ? <div className="space-y-2">{payment.allocations.map((allocation) => <div key={allocation.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3"><div><strong>{allocation.invoice_number}</strong><p className="text-sm text-muted-foreground">{allocation.term_name} · <MoneyDisplay amount={allocation.amount} /></p></div><div className="flex gap-2">{canChange && <Button size="sm" variant="outline" onClick={() => { setSelected(allocation); setMode("change"); setAmount(allocation.amount); setReason(""); }}>Change amount</Button>}{canReverse && <Button size="sm" variant="outline" onClick={() => { setSelected(allocation); setMode("reverse"); setReason(""); }}>Reverse</Button>}</div></div>)}</div> : <div className="space-y-3"><p>{mode === "change" ? "Change" : "Reverse"} allocation for <strong>{selected.invoice_number}</strong> · current amount <MoneyDisplay amount={selected.amount} /></p>{mode === "change" && <div className="space-y-1"><Label htmlFor={`allocation-amount-${payment.id}`}>New amount</Label><Input id={`allocation-amount-${payment.id}`} inputMode="decimal" value={amount} onChange={(event) => setAmount(event.target.value)} /></div>}<div className="space-y-1"><Label htmlFor={`allocation-reason-${payment.id}`}>Reason</Label><Input id={`allocation-reason-${payment.id}`} maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /></div><p className="text-sm text-muted-foreground">Changes take effect immediately. Actual changes are recorded in Allocation History.</p><DialogFooter><Button variant="outline" disabled={correction.isPending} onClick={() => setSelected(null)}>Back</Button><Button disabled={correction.isPending || !reason.trim() || (mode === "change" && !amount.trim())} onClick={() => correction.mutate()}>{correction.isPending ? "Saving…" : mode === "change" ? "Save change" : "Confirm reversal"}</Button></DialogFooter></div>}
      </DialogContent>
    </Dialog>
  </>;
}
