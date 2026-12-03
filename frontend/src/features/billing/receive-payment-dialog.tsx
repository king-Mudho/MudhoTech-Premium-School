"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Banknote, Printer } from "lucide-react";
import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { toast } from "sonner";

import { MoneyDisplay } from "@/components/shared/money";
import { PrintReceipt } from "@/features/billing/print-receipt";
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
import { currencyService } from "@/services/currency";
import { learnersService } from "@/services/learners";
import { PAYMENT_METHODS, type PaymentMethodCode, type Receipt } from "@/types/billing";

export function ReceivePaymentDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [lastPaymentId, setLastPaymentId] = useState<number | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  useEffect(() => {
    const clear = () => setReceipt(null);
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, []);

  async function printReceipt() {
    if (lastPaymentId === null) return;
    try {
      const result = await billingService.receipt(lastPaymentId);
      flushSync(() => setReceipt(result));
      window.print();
    } catch {
      toast.error("Could not load the receipt for printing.");
    }
  }
  const [search, setSearch] = useState("");
  const [learnerId, setLearnerId] = useState<string>("");
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState<PaymentMethodCode>("cash");
  const [reference, setReference] = useState("");
  const [autoAllocate, setAutoAllocate] = useState(true);
  /** Currency actually tendered. Empty means the base currency. */
  const [tenderCurrency, setTenderCurrency] = useState("");

  const learners = useQuery({
    queryKey: ["learners", "picker", search],
    queryFn: () => learnersService.list({ search: search || undefined, page_size: 20 }),
    enabled: open,
  });

  const currencies = useQuery({
    queryKey: ["currency", "currencies"],
    queryFn: () => currencyService.listCurrencies({ page_size: 100 }),
    enabled: open,
  });
  const baseCurrency = currencies.data?.results.find((c) => c.is_base);
  const foreign = tenderCurrency !== "" && tenderCurrency !== baseCurrency?.code;

  // What the cashier is about to bank, in the base currency. A preview only —
  // the authoritative conversion happens server-side and is pinned to the
  // payment, so this can never be the number that gets recorded.
  const preview = useQuery({
    queryKey: ["currency", "convert", amount, tenderCurrency],
    queryFn: () =>
      currencyService.convert({
        amount,
        from_currency: tenderCurrency,
        to_currency: baseCurrency!.code,
      }),
    enabled: open && foreign && amount.trim() !== "" && Number(amount) > 0,
    retry: false,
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
        // Omitted for the base currency, which keeps the common case identical.
        ...(foreign ? { tender_currency: tenderCurrency } : {}),
      }),
    onSuccess: (payment) => {
      setLastPaymentId(payment.id);
      toast.success(`Receipt ${payment.number} recorded.`);
      queryClient.invalidateQueries({ queryKey: ["billing"] });
      setOpen(false);
      setLearnerId("");
      setAmount("");
      setReference("");
      setTenderCurrency("");
    },
    onError: (error) => {
      // 409 for over-allocation, learner mismatch, cancelled invoice.
      toast.error(
        error instanceof ApiError ? error.message : "Could not record the payment."
      );
    },
  });

  return (
    <>
    {lastPaymentId !== null ? <Button size="sm" variant="outline" onClick={printReceipt}><Printer className="size-4" aria-hidden /> Print last receipt</Button> : null}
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
                <Label htmlFor="pay-currency">Currency tendered</Label>
                <Select
                  value={tenderCurrency || (baseCurrency?.code ?? "")}
                  onValueChange={setTenderCurrency}
                >
                  <SelectTrigger id="pay-currency">
                    <SelectValue placeholder="Base currency" />
                  </SelectTrigger>
                  <SelectContent>
                    {currencies.data?.results
                      .filter((c) => c.is_active)
                      .map((c) => (
                        <SelectItem key={c.id} value={c.code}>
                          {c.code} — {c.name}
                          {c.is_base ? " (base)" : ""}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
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

            {foreign ? (
              <div className="rounded-md border bg-muted/40 p-3 text-sm">
                {preview.isError ? (
                  <p className="text-destructive">
                    No exchange rate is in force for {tenderCurrency} today. Record
                    one under Settings → Exchange Rates before taking this payment.
                  </p>
                ) : preview.data ? (
                  <>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        Banked in {preview.data.to_currency}
                      </span>
                      <MoneyDisplay
                        amount={preview.data.converted}
                        className="font-medium"
                      />
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      At today&apos;s rate. The rate in force on the receipt date is
                      recorded against the payment and never re-applied later.
                    </p>
                  </>
                ) : (
                  <p className="text-muted-foreground">
                    Enter an amount to see the converted value.
                  </p>
                )}
              </div>
            ) : null}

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
    {receipt ? <PrintReceipt receipt={receipt} /> : null}
    </>
  );
}
