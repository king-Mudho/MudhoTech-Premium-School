"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Banknote } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { MoneyDisplay } from "@/components/shared/money";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { PAYMENT_METHODS, type PaymentMethodCode } from "@/types/billing";

export function ReceivePaymentDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [learnerId, setLearnerId] = useState<string>("");
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<PaymentMethodCode>("cash");
  const [reference, setReference] = useState("");
  const [autoAllocate, setAutoAllocate] = useState(true);

  const learners = useQuery({
    queryKey: ["learners", "picker", search],
    queryFn: () => learnersService.list({ search: search || undefined, page_size: 20 }),
    enabled: open,
  });

  // Show what the learner currently owes, so the cashier has context.
  const statement = useQuery({
    queryKey: ["billing", "statement", learnerId],
    queryFn: () => billingService.statement(Number(learnerId)),
    enabled: Boolean(learnerId),
  });

  const receive = useMutation({
    mutationFn: () =>
      billingService.receivePayment({
        learner: Number(learnerId),
        // Sent as a string; the backend parses it as Decimal.
        amount,
        method,
        reference,
        auto_allocate: autoAllocate,
      }),
    onSuccess: (payment) => {
      toast.success(`Receipt ${payment.number} recorded.`);
      queryClient.invalidateQueries({ queryKey: ["billing"] });
      setOpen(false);
      setLearnerId("");
      setAmount("");
      setReference("");
    },
    onError: (error) => {
      // 409 for over-allocation, learner mismatch, cancelled invoice.
      toast.error(
        error instanceof ApiError ? error.message : "Could not record the payment."
      );
    },
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Banknote className="size-4" aria-hidden /> Receive payment
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!learnerId || !amount) {
              toast.error("Choose a learner and enter an amount.");
              return;
            }
            receive.mutate();
          }}
        >
          <DialogHeader>
            <DialogTitle>Receive payment</DialogTitle>
            <DialogDescription>
              Money not applied to an invoice is held as credit on the learner&apos;s
              account.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 py-4">
            <div className="space-y-2">
              <Label htmlFor="pay-search">Find learner</Label>
              <Input
                id="pay-search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Name or admission number"
              />
              <Select value={learnerId} onValueChange={setLearnerId}>
                <SelectTrigger aria-label="Learner">
                  <SelectValue placeholder="Select a learner" />
                </SelectTrigger>
                <SelectContent>
                  {learners.data?.results.map((l) => (
                    <SelectItem key={l.id} value={String(l.id)}>
                      {l.full_name} — {l.admission_no}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {statement.data ? (
              <div className="rounded-md border bg-muted/40 p-3 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Currently owing</span>
                  <MoneyDisplay amount={statement.data.balance} className="font-medium" />
                </div>
                {statement.data.unallocated_credit !== "0.0000" ? (
                  <div className="mt-1 flex justify-between">
                    <span className="text-muted-foreground">Credit on account</span>
                    <MoneyDisplay amount={statement.data.unallocated_credit} />
                  </div>
                ) : null}
              </div>
            ) : null}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="pay-amount">Amount</Label>
                <Input
                  id="pay-amount"
                  inputMode="decimal"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  className="tabular-figures"
                  placeholder="0.00"
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="pay-method">Method</Label>
                <Select
                  value={method}
                  onValueChange={(v) => setMethod(v as PaymentMethodCode)}
                >
                  <SelectTrigger id="pay-method">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {PAYMENT_METHODS.map((m) => (
                      <SelectItem key={m.value} value={m.value}>
                        {m.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="pay-ref">Reference</Label>
              <Input
                id="pay-ref"
                value={reference}
                onChange={(e) => setReference(e.target.value)}
                placeholder="Transaction or cheque number"
              />
            </div>

            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={autoAllocate}
                onCheckedChange={(c) => setAutoAllocate(c === true)}
              />
              Apply to outstanding invoices, oldest first
            </label>
          </div>

          <DialogFooter>
            <Button type="submit" disabled={receive.isPending}>
              {receive.isPending ? "Recording…" : "Record payment"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
