"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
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
import { ApiError } from "@/services/client";
import { currencyService } from "@/services/currency";

function today() {
  return new Date().toISOString().slice(0, 10);
}

export function RecordRateDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [currencyId, setCurrencyId] = useState("");
  const [rate, setRate] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(today());
  const [source, setSource] = useState("manual");
  const [note, setNote] = useState("");

  const currencies = useQuery({
    queryKey: ["currency", "currencies"],
    queryFn: () => currencyService.listCurrencies({ page_size: 100 }),
    enabled: open,
  });

  const base = currencies.data?.results.find((c) => c.is_base);
  // The base currency has no rate — it is 1 by definition — so it is not offered.
  const selectable =
    currencies.data?.results.filter((c) => c.is_active && !c.is_base) ?? [];

  const record = useMutation({
    mutationFn: () =>
      currencyService.recordRate({
        currency: Number(currencyId),
        // Sent as a string. Rates are Decimal on the server and are never
        // routed through a JS number on the way there.
        rate,
        effective_from: effectiveFrom,
        source,
        note,
      }),
    onSuccess: (created) => {
      toast.success(
        `${created.currency_code} recorded at ${created.rate} from ${created.effective_from}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["currency"] });
      setOpen(false);
      setRate("");
      setNote("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not record the rate."
      );
    },
  });

  const canSubmit = currencyId !== "" && rate.trim() !== "" && Number(rate) > 0;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="size-4" aria-hidden /> Record rate
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Record an exchange rate</DialogTitle>
          <DialogDescription>
            Rates are append-only. Recording a new one never overwrites an older
            one, so past receipts and reports keep the figures they were produced
            with.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="rate-currency">Currency</Label>
            <Select value={currencyId} onValueChange={setCurrencyId}>
              <SelectTrigger id="rate-currency">
                <SelectValue placeholder="Select a currency" />
              </SelectTrigger>
              <SelectContent>
                {selectable.map((currency) => (
                  <SelectItem key={currency.id} value={String(currency.id)}>
                    {currency.code} — {currency.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label htmlFor="rate-value">
              Units per 1 {base?.code ?? "base unit"}
            </Label>
            <Input
              id="rate-value"
              inputMode="decimal"
              value={rate}
              placeholder="18.5000"
              onChange={(event) => setRate(event.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              How many units of the selected currency equal one{" "}
              {base?.code ?? "base unit"}. There is only one rate per currency —
              the reverse direction is derived from it, so the two can never
              disagree.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="rate-from">Effective from</Label>
              <Input
                id="rate-from"
                type="date"
                value={effectiveFrom}
                onChange={(event) => setEffectiveFrom(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="rate-source">Source</Label>
              <Select value={source} onValueChange={setSource}>
                <SelectTrigger id="rate-source">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="manual">Entered manually</SelectItem>
                  <SelectItem value="bank">Bank / interbank</SelectItem>
                  <SelectItem value="official">Official / central bank</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="rate-note">Note</Label>
            <Input
              id="rate-note"
              value={note}
              placeholder="Optional"
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            disabled={!canSubmit || record.isPending}
            onClick={() => record.mutate()}
          >
            {record.isPending ? "Recording…" : "Record rate"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
