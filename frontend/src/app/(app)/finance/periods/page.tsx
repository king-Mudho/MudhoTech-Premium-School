"use client";

/**
 * Fiscal periods — the accounting calendar the ledger posts into.
 *
 * ★ Legacy had `bankrec_yrperiod`: a table of year strings with an `active`
 * flag used only to filter a dropdown. Nothing stopped a posting into a prior
 * year, so a signed-off trial balance could change after the fact. Here every
 * journal entry must fall inside a period, closing a period is refused while a
 * draft still sits in it, and reopening is its own separate, permissioned act.
 */

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, LockOpen, Plus } from "lucide-react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { financeService } from "@/services/finance";
import { settingsService } from "@/services/settings";

function NewPeriodDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [year, setYear] = useState("");

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 100 }),
    enabled: open,
  });

  const currentYearId = useMemo(
    () => years.data?.results.find((y) => y.is_current)?.id,
    [years.data]
  );
  const effectiveYear = year || (currentYearId ? String(currentYearId) : "");

  const create = useMutation({
    mutationFn: () =>
      financeService.createPeriod({
        name: name.trim(),
        start_date: startDate,
        end_date: endDate,
        academic_year: effectiveYear ? Number(effectiveYear) : null,
      }),
    onSuccess: (period) => {
      toast.success(`${period.name} opened.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "periods"] });
      setOpen(false);
      setName("");
      setStartDate("");
      setEndDate("");
      setYear("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not open the period."
      );
    },
  });

  const datesOk = Boolean(startDate) && Boolean(endDate) && endDate >= startDate;
  const canSubmit = name.trim().length > 0 && datesOk;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="size-4" aria-hidden /> New period
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Open a fiscal period</DialogTitle>
          <DialogDescription>
            Journal entries must fall inside a period. Periods should not overlap.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="fp-name">Name</Label>
            <Input
              id="fp-name"
              placeholder="e.g. 2026 — Term 1"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="fp-start">Starts</Label>
              <Input
                id="fp-start"
                type="date"
                value={startDate}
                onChange={(event) => setStartDate(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fp-end">Ends</Label>
              <Input
                id="fp-end"
                type="date"
                value={endDate}
                onChange={(event) => setEndDate(event.target.value)}
              />
            </div>
          </div>
          {startDate && endDate && endDate < startDate ? (
            <p className="text-xs text-destructive">
              The period ends before it starts.
            </p>
          ) : null}

          <div className="space-y-2">
            <Label htmlFor="fp-year">Academic year (optional)</Label>
            <Select value={effectiveYear} onValueChange={setYear}>
              <SelectTrigger id="fp-year">
                <SelectValue placeholder="Not tied to a year" />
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
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            disabled={!canSubmit || create.isPending}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Opening…" : "Open period"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function FiscalPeriodsPage() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canApprove = can("finance.journal", "approve");

  const periods = useQuery({
    queryKey: ["finance", "periods"],
    queryFn: () => financeService.listPeriods({ page_size: 100 }),
  });

  const close = useMutation({
    mutationFn: (id: number) => financeService.closePeriod(id),
    onSuccess: (period) => {
      toast.success(`${period.name} closed.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "periods"] });
    },
    onError: (error) => {
      // The server refuses while any draft entry sits in the period.
      toast.error(
        error instanceof ApiError ? error.message : "Could not close the period."
      );
    },
  });

  const reopen = useMutation({
    mutationFn: (id: number) => financeService.reopenPeriod(id),
    onSuccess: (period) => {
      toast.success(`${period.name} reopened.`);
      void queryClient.invalidateQueries({ queryKey: ["finance", "periods"] });
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not reopen the period."
      );
    },
  });

  const rows = periods.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Fiscal Periods"
        description="The accounting calendar. Every journal entry must fall inside an open period."
        crumbs={[{ label: "Finance" }, { label: "Fiscal Periods" }]}
        actions={
          <PermissionGate module="finance.journal" action="add">
            <NewPeriodDialog />
          </PermissionGate>
        }
      />

      <Card>
        <CardContent className="pt-6">
          {periods.isLoading ? (
            <TableSkeleton rows={4} columns={4} />
          ) : periods.isError ? (
            <ErrorState
              message="Could not load fiscal periods."
              onRetry={() => periods.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No fiscal periods"
              description="Open a period before posting anything to the ledger."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Period</TableHead>
                    <TableHead className="w-56">Dates</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="w-32 text-end">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((period) => (
                    <TableRow key={period.id}>
                      <TableCell className="font-medium">{period.name}</TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {period.start_date} → {period.end_date}
                      </TableCell>
                      <TableCell>
                        <Badge variant={period.is_closed ? "secondary" : "default"}>
                          {period.is_closed ? "Closed" : "Open"}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end">
                        {canApprove ? (
                          period.is_closed ? (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={reopen.isPending}
                              onClick={() => reopen.mutate(period.id)}
                            >
                              <LockOpen className="size-4" aria-hidden /> Reopen
                            </Button>
                          ) : (
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={close.isPending}
                              onClick={() => {
                                if (
                                  window.confirm(
                                    `Close ${period.name}? Nothing further can be posted into it until it is reopened.`
                                  )
                                ) {
                                  close.mutate(period.id);
                                }
                              }}
                            >
                              <Lock className="size-4" aria-hidden /> Close
                            </Button>
                          )
                        ) : (
                          <span className="text-sm text-muted-foreground">—</span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          <p className="mt-4 text-sm text-muted-foreground">
            Closing is refused while any draft entry remains in the period —
            closing the books over an unposted entry would lose it silently.
          </p>
        </CardContent>
      </Card>
    </>
  );
}
