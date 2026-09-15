"use client";

/**
 * Discount records — staff-child, sibling, bursary and the like.
 *
 * ★ Legacy `fees_discounts` only ever supported a fixed amount. Percentage
 * discounts are first-class here because schools routinely grant them. A
 * discount is a named record; applying one to an invoice is a separate, audited
 * act (an `approve` permission), because it changes what a family owes.
 */

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Percent } from "lucide-react";
import { toast } from "sonner";

import { MoneyDisplay } from "@/components/shared/money";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";

export function ManageDiscountsDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<"fixed" | "percent">("percent");
  const [value, setValue] = useState("");

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 100 }),
    enabled: open,
  });
  const discounts = useQuery({
    queryKey: ["billing", "discounts"],
    queryFn: () => billingService.listDiscounts({ page_size: 200 }),
    enabled: open,
  });

  const currentYearId = useMemo(
    () => years.data?.results.find((y) => y.is_current)?.id,
    [years.data]
  );

  const create = useMutation({
    mutationFn: () =>
      billingService.createDiscount({
        academic_year: Number(currentYearId),
        name: name.trim(),
        kind,
        value: value.trim(),
      }),
    onSuccess: (discount) => {
      toast.success(`${discount.name} added.`);
      void queryClient.invalidateQueries({ queryKey: ["billing", "discounts"] });
      setName("");
      setValue("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the discount."
      );
    },
  });

  const valueOk =
    /^\d+(\.\d{1,4})?$/.test(value.trim()) &&
    (kind === "fixed" || Number(value) <= 100);
  const canSubmit = name.trim().length > 0 && valueOk && Boolean(currentYearId);
  const rows = discounts.data?.results ?? [];

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          <Percent className="size-4" aria-hidden /> Discounts
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Discounts</DialogTitle>
          <DialogDescription>
            Named discounts for the current academic year. Apply one to an
            invoice from the invoice list.
          </DialogDescription>
        </DialogHeader>

        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (canSubmit) create.mutate();
          }}
        >
          <div className="flex-1 space-y-1">
            <Label htmlFor="dc-name">Name</Label>
            <Input
              id="dc-name"
              placeholder="e.g. Sibling discount"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <div className="w-28 space-y-1">
            <Label htmlFor="dc-kind">Kind</Label>
            <Select
              value={kind}
              onValueChange={(next) => setKind(next as "fixed" | "percent")}
            >
              <SelectTrigger id="dc-kind">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="percent">Percent</SelectItem>
                <SelectItem value="fixed">Fixed</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="w-24 space-y-1">
            <Label htmlFor="dc-value">{kind === "percent" ? "%" : "Amount"}</Label>
            <Input
              id="dc-value"
              inputMode="decimal"
              value={value}
              onChange={(event) => setValue(event.target.value)}
            />
          </div>
          <Button type="submit" disabled={!canSubmit || create.isPending}>
            Add
          </Button>
        </form>
        {value.length > 0 && !valueOk ? (
          <p className="text-xs text-destructive">
            {kind === "percent"
              ? "Enter a percentage between 0 and 100."
              : "Enter a non-negative amount."}
          </p>
        ) : null}

        <div className="max-h-64 overflow-y-auto rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead className="w-24">Kind</TableHead>
                <TableHead className="w-24 text-end">Value</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={3} className="text-sm text-muted-foreground">
                    No discounts yet.
                  </TableCell>
                </TableRow>
              ) : (
                rows.map((discount) => (
                  <TableRow key={discount.id}>
                    <TableCell className="font-medium">{discount.name}</TableCell>
                    <TableCell className="capitalize text-muted-foreground">
                      {discount.kind}
                    </TableCell>
                    <TableCell className="text-end tabular-figures">
                      {discount.kind === "percent" ? (
                        `${discount.value}%`
                      ) : (
                        <MoneyDisplay amount={discount.value} />
                      )}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </DialogContent>
    </Dialog>
  );
}
