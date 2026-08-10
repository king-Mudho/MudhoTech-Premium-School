"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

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
import { ApiError } from "@/services/client";
import { currencyService } from "@/services/currency";

export function CurrencyFormDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [symbol, setSymbol] = useState("");
  const [decimalPlaces, setDecimalPlaces] = useState("2");
  const [isActive, setIsActive] = useState(true);

  const create = useMutation({
    mutationFn: () =>
      currencyService.createCurrency({
        code: code.trim().toUpperCase(),
        name: name.trim(),
        symbol: symbol.trim(),
        decimal_places: Number(decimalPlaces),
        is_active: isActive,
      }),
    onSuccess: (currency) => {
      toast.success(`${currency.code} added.`);
      void queryClient.invalidateQueries({ queryKey: ["currency"] });
      setOpen(false);
      setCode("");
      setName("");
      setSymbol("");
      setDecimalPlaces("2");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the currency."
      );
    },
  });

  const canSubmit = code.trim().length >= 3 && name.trim().length > 0;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="size-4" aria-hidden /> Add currency
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a currency</DialogTitle>
          <DialogDescription>
            One list for every currency the school handles. Mark one as the base
            from the table; the base is not set here.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="cur-code">ISO code</Label>
              <Input
                id="cur-code"
                value={code}
                maxLength={3}
                placeholder="ZAR"
                onChange={(event) => setCode(event.target.value.toUpperCase())}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="cur-symbol">Symbol</Label>
              <Input
                id="cur-symbol"
                value={symbol}
                maxLength={8}
                placeholder="R"
                onChange={(event) => setSymbol(event.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="cur-name">Name</Label>
            <Input
              id="cur-name"
              value={name}
              placeholder="South African Rand"
              onChange={(event) => setName(event.target.value)}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="cur-dp">Decimal places</Label>
            <Input
              id="cur-dp"
              type="number"
              min={0}
              max={6}
              value={decimalPlaces}
              onChange={(event) => setDecimalPlaces(event.target.value)}
              className="w-28"
            />
          </div>

          <div className="flex items-center gap-2">
            <Checkbox
              id="cur-active"
              checked={isActive}
              onCheckedChange={(checked) => setIsActive(checked === true)}
            />
            <Label htmlFor="cur-active" className="font-normal">
              Active
            </Label>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Adding…" : "Add currency"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
