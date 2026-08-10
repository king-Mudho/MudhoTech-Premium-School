"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { MoneyDisplay } from "@/components/shared/money";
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
import { financeService, type JournalLineInput } from "@/services/finance";

interface DraftLine {
  account: string;
  debit: string;
  credit: string;
  description: string;
}

const EMPTY_LINE: DraftLine = { account: "", debit: "", credit: "", description: "" };

function today() {
  return new Date().toISOString().slice(0, 10);
}

/**
 * Sum a column of decimal strings without floating point.
 *
 * Displayed only, to show the operator whether the entry balances before they
 * submit — the authoritative check is server-side, and it is the one that
 * decides. Working in minor units keeps this display honest rather than
 * off-by-a-cent.
 */
function sumMinorUnits(values: string[]) {
  return values.reduce((total, raw) => {
    const text = raw.trim();
    if (!text) return total;
    const [whole = "0", fraction = ""] = text.split(".");
    const digits = `${whole}${fraction.padEnd(4, "0").slice(0, 4)}`.replace(/[^\d-]/g, "");
    const parsed = Number.parseInt(digits || "0", 10);
    return total + (Number.isNaN(parsed) ? 0 : parsed);
  }, 0);
}

function formatMinorUnits(value: number) {
  const negative = value < 0;
  const digits = String(Math.abs(value)).padStart(5, "0");
  return `${negative ? "-" : ""}${digits.slice(0, -4)}.${digits.slice(-4)}`;
}

export function JournalEntryDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [entryDate, setEntryDate] = useState(today());
  const [narration, setNarration] = useState("");
  const [reference, setReference] = useState("");
  const [lines, setLines] = useState<DraftLine[]>([{ ...EMPTY_LINE }, { ...EMPTY_LINE }]);

  const accounts = useQuery({
    queryKey: ["finance", "accounts", "postable"],
    queryFn: () => financeService.listAccounts({ page_size: 300, is_active: true }),
    enabled: open,
  });
  // Only leaf accounts are postable — posting to a heading is what makes a
  // chart of accounts stop adding up.
  const postable = accounts.data?.results.filter((a) => a.is_postable) ?? [];

  const totalDebit = sumMinorUnits(lines.map((l) => l.debit));
  const totalCredit = sumMinorUnits(lines.map((l) => l.credit));
  const difference = totalDebit - totalCredit;
  const balanced = difference === 0 && totalDebit > 0;
  const complete =
    narration.trim() !== "" &&
    lines.filter((l) => l.account && (l.debit || l.credit)).length >= 2;

  function updateLine(index: number, patch: Partial<DraftLine>) {
    setLines((current) =>
      current.map((line, i) => (i === index ? { ...line, ...patch } : line))
    );
  }

  function reset() {
    setNarration("");
    setReference("");
    setLines([{ ...EMPTY_LINE }, { ...EMPTY_LINE }]);
  }

  const save = useMutation({
    mutationFn: (post: boolean) =>
      financeService.createEntry({
        entry_date: entryDate,
        narration,
        reference,
        post,
        lines: lines
          .filter((line) => line.account && (line.debit || line.credit))
          .map<JournalLineInput>((line) => ({
            account: Number(line.account),
            debit: line.debit || "0",
            credit: line.credit || "0",
            description: line.description,
          })),
      }),
    onSuccess: (entry) => {
      toast.success(
        entry.status === "posted"
          ? `${entry.number} posted.`
          : `${entry.number} saved as a draft.`
      );
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
      setOpen(false);
      reset();
    },
    onError: (error) => {
      // 409 for unbalanced, closed period, non-postable account.
      toast.error(
        error instanceof ApiError ? error.message : "Could not save the entry."
      );
    },
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="size-4" aria-hidden /> New entry
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>New journal entry</DialogTitle>
          <DialogDescription>
            The whole entry is saved in one request, and debits must equal
            credits before it will post.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="space-y-2">
              <Label htmlFor="je-date">Date</Label>
              <Input
                id="je-date"
                type="date"
                value={entryDate}
                onChange={(e) => setEntryDate(e.target.value)}
              />
            </div>
            <div className="space-y-2 sm:col-span-2">
              <Label htmlFor="je-narration">Narration</Label>
              <Input
                id="je-narration"
                value={narration}
                placeholder="What this entry records"
                onChange={(e) => setNarration(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="je-ref">Reference</Label>
            <Input
              id="je-ref"
              value={reference}
              placeholder="Optional"
              onChange={(e) => setReference(e.target.value)}
            />
          </div>

          <div className="space-y-2">
            <Label>Lines</Label>
            <div className="space-y-2">
              {lines.map((line, index) => (
                <div
                  key={index}
                  className="grid grid-cols-1 gap-2 rounded-md border p-2 sm:grid-cols-[1fr_120px_120px_auto]"
                >
                  <Select
                    value={line.account}
                    onValueChange={(value) => updateLine(index, { account: value })}
                  >
                    <SelectTrigger aria-label={`Account for line ${index + 1}`}>
                      <SelectValue placeholder="Account" />
                    </SelectTrigger>
                    <SelectContent>
                      {postable.map((account) => (
                        <SelectItem key={account.id} value={String(account.id)}>
                          {account.code} — {account.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <Input
                    inputMode="decimal"
                    className="tabular-figures"
                    placeholder="Debit"
                    aria-label={`Debit for line ${index + 1}`}
                    value={line.debit}
                    onChange={(e) =>
                      // A line is one-sided: typing a debit clears the credit.
                      updateLine(index, { debit: e.target.value, credit: "" })
                    }
                  />
                  <Input
                    inputMode="decimal"
                    className="tabular-figures"
                    placeholder="Credit"
                    aria-label={`Credit for line ${index + 1}`}
                    value={line.credit}
                    onChange={(e) =>
                      updateLine(index, { credit: e.target.value, debit: "" })
                    }
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove line ${index + 1}`}
                    disabled={lines.length <= 2}
                    onClick={() =>
                      setLines((current) => current.filter((_, i) => i !== index))
                    }
                  >
                    <Trash2 className="size-4" aria-hidden />
                  </Button>
                </div>
              ))}
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setLines((current) => [...current, { ...EMPTY_LINE }])}
            >
              <Plus className="size-4" aria-hidden /> Add line
            </Button>
          </div>

          <div className="rounded-md border bg-muted/40 p-3 text-sm">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Total debits</span>
              <MoneyDisplay amount={formatMinorUnits(totalDebit)} currency="" />
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Total credits</span>
              <MoneyDisplay amount={formatMinorUnits(totalCredit)} currency="" />
            </div>
            <div className="mt-1 flex justify-between border-t pt-1 font-medium">
              <span>{balanced ? "Balanced" : "Out by"}</span>
              {balanced ? (
                <span className="text-emerald-600 dark:text-emerald-500">✓</span>
              ) : (
                <MoneyDisplay
                  amount={formatMinorUnits(difference)}
                  currency=""
                  className="text-destructive"
                />
              )}
            </div>
          </div>
        </div>

        <DialogFooter className="gap-2">
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            variant="outline"
            disabled={!complete || save.isPending}
            onClick={() => save.mutate(false)}
          >
            Save draft
          </Button>
          <Button
            disabled={!complete || !balanced || save.isPending}
            onClick={() => save.mutate(true)}
          >
            {save.isPending ? "Posting…" : "Post entry"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
