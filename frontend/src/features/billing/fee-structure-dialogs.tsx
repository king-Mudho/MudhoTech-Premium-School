"use client";

/**
 * Building a fee structure: create the structure, then price fee types onto it
 * as lines. An invoice raised from a structure copies its lines at that moment
 * — editing the structure afterwards changes only what the *next* invoice costs.
 */

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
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
import { academicsService } from "@/services/academics";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";

const NO_LEVEL = "__all__";

export function NewFeeStructureDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [year, setYear] = useState("");
  const [term, setTerm] = useState("");
  const [classLevel, setClassLevel] = useState(NO_LEVEL);

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 100 }),
    enabled: open,
  });
  const classLevels = useQuery({
    queryKey: ["academics", "class-levels"],
    queryFn: () => academicsService.listClassLevels({ page_size: 100 }),
    enabled: open,
  });

  const currentYearId = useMemo(
    () => years.data?.results.find((y) => y.is_current)?.id,
    [years.data]
  );
  const effectiveYear = year || (currentYearId ? String(currentYearId) : "");
  const yearRow = years.data?.results.find(
    (y) => String(y.id) === effectiveYear
  );

  const create = useMutation({
    mutationFn: () =>
      billingService.createStructure({
        academic_year: Number(effectiveYear),
        term: Number(term),
        class_level: classLevel === NO_LEVEL ? null : Number(classLevel),
        name: name.trim(),
      }),
    onSuccess: (structure) => {
      toast.success(`${structure.name} created. Add its charges as lines.`);
      void queryClient.invalidateQueries({ queryKey: ["billing", "fee-structures"] });
      setOpen(false);
      setName("");
      setTerm("");
      setClassLevel(NO_LEVEL);
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError
          ? error.message
          : "Could not create the structure."
      );
    },
  });

  const canSubmit =
    name.trim().length > 0 && Boolean(effectiveYear) && Boolean(term);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="size-4" aria-hidden /> New structure
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>New fee structure</DialogTitle>
          <DialogDescription>
            One term. Leave the class level blank to price every class the same.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="fs-name">Name</Label>
            <Input
              id="fs-name"
              placeholder="e.g. Day scholars — Term 1"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="fs-year">Academic year</Label>
              <Select value={effectiveYear} onValueChange={setYear}>
                <SelectTrigger id="fs-year">
                  <SelectValue placeholder="Select" />
                </SelectTrigger>
                <SelectContent>
                  {years.data?.results.map((y) => (
                    <SelectItem key={y.id} value={String(y.id)}>
                      {y.name}
                      {y.is_current ? " (current)" : ""}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="fs-term">Term</Label>
              <Select value={term} onValueChange={setTerm}>
                <SelectTrigger id="fs-term">
                  <SelectValue placeholder="Select" />
                </SelectTrigger>
                <SelectContent>
                  {(yearRow?.terms ?? []).map((t) => (
                    <SelectItem key={t.id} value={String(t.id)}>
                      {t.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="fs-level">Class level</Label>
            <Select value={classLevel} onValueChange={setClassLevel}>
              <SelectTrigger id="fs-level">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NO_LEVEL}>Every class</SelectItem>
                {classLevels.data?.results.map((level) => (
                  <SelectItem key={level.id} value={String(level.id)}>
                    {level.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Creating…" : "Create structure"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function AddStructureLineDialog({ structureId }: { structureId: number }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [feeType, setFeeType] = useState("");
  const [amount, setAmount] = useState("");
  const [dueOn, setDueOn] = useState("");

  const feeTypes = useQuery({
    queryKey: ["billing", "fee-types"],
    queryFn: () => billingService.listFeeTypes({ page_size: 200, is_active: true }),
    enabled: open,
  });

  const add = useMutation({
    mutationFn: () =>
      billingService.addStructureLine({
        structure: structureId,
        fee_type: Number(feeType),
        amount: amount.trim(),
        due_on: dueOn || null,
      }),
    onSuccess: () => {
      toast.success("Charge added to the structure.");
      void queryClient.invalidateQueries({ queryKey: ["billing", "fee-structures"] });
      setOpen(false);
      setFeeType("");
      setAmount("");
      setDueOn("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the charge."
      );
    },
  });

  // A plain non-negative decimal. The server is the authority; this only stops
  // an obviously malformed value being sent.
  const amountOk = /^\d+(\.\d{1,4})?$/.test(amount.trim());
  const canSubmit = Boolean(feeType) && amountOk;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          <Plus className="size-4" aria-hidden /> Add charge
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a charge</DialogTitle>
          <DialogDescription>
            One fee type, one amount. Each fee type appears at most once per
            structure.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="sl-type">Fee type</Label>
            <Select value={feeType} onValueChange={setFeeType}>
              <SelectTrigger id="sl-type">
                <SelectValue placeholder="Select a fee type" />
              </SelectTrigger>
              <SelectContent>
                {feeTypes.data?.results.map((ft) => (
                  <SelectItem key={ft.id} value={String(ft.id)}>
                    {ft.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {(feeTypes.data?.results.length ?? 0) === 0 && !feeTypes.isLoading ? (
              <p className="text-xs text-muted-foreground">
                No fee types yet — add some from “Fee types” first.
              </p>
            ) : null}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="sl-amount">Amount</Label>
              <Input
                id="sl-amount"
                inputMode="decimal"
                placeholder="0.00"
                value={amount}
                onChange={(event) => setAmount(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="sl-due">Due on (optional)</Label>
              <Input
                id="sl-due"
                type="date"
                value={dueOn}
                onChange={(event) => setDueOn(event.target.value)}
              />
            </div>
          </div>
          {amount.length > 0 && !amountOk ? (
            <p className="text-xs text-destructive">
              Enter a non-negative amount, e.g. 250 or 250.00.
            </p>
          ) : null}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || add.isPending} onClick={() => add.mutate()}>
            {add.isPending ? "Adding…" : "Add charge"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
