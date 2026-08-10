"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/services/client";
import { fixedAssetsService } from "@/services/fixedassets";
import { CHARGE_REASON_LABEL } from "@/types/fixedassets";

function yearStart() {
  return `${new Date().getFullYear()}-01-01`;
}

function today() {
  return new Date().toISOString().slice(0, 10);
}

export default function DepreciationPage() {
  const queryClient = useQueryClient();
  const [periodStart, setPeriodStart] = useState(yearStart());
  const [periodEnd, setPeriodEnd] = useState(today());

  const preview = useQuery({
    queryKey: ["fixedassets", "preview", periodStart, periodEnd],
    queryFn: () => fixedAssetsService.previewRun(periodStart, periodEnd),
    enabled: Boolean(periodStart && periodEnd),
    retry: false,
  });

  const runs = useQuery({
    queryKey: ["fixedassets", "runs"],
    queryFn: () => fixedAssetsService.listRuns({ page_size: 50 }),
  });

  const createRun = useMutation({
    mutationFn: () =>
      fixedAssetsService.createRun({
        period_start: periodStart,
        period_end: periodEnd,
      }),
    onSuccess: (run) => {
      toast.success(`Draft run created for ${run.period_start} → ${run.period_end}.`);
      void queryClient.invalidateQueries({ queryKey: ["fixedassets"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not create the run."
      ),
  });

  const postRun = useMutation({
    mutationFn: (id: number) => fixedAssetsService.postRun(id),
    onSuccess: (run) => {
      toast.success(`Run posted as ${run.journal_entry_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["fixedassets"] });
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not post the run."
      ),
  });

  const deleteRun = useMutation({
    mutationFn: (id: number) => fixedAssetsService.deleteRun(id),
    onSuccess: () => {
      toast.success("Draft run discarded.");
      void queryClient.invalidateQueries({ queryKey: ["fixedassets"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not discard the run."
      ),
  });

  const previewRows = preview.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Depreciation"
        description="Preview a period across the whole register, then post it to the General Ledger."
        crumbs={[{ label: "Fixed Assets" }, { label: "Depreciation" }]}
      />

      <Card className="mb-6">
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Preview a period</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="dp-from">From</Label>
              <Input
                id="dp-from"
                type="date"
                className="w-44"
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="dp-to">To</Label>
              <Input
                id="dp-to"
                type="date"
                className="w-44"
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
              />
            </div>
            <PermissionGate module="fixedassets.depreciation" action="add">
              <Button
                disabled={createRun.isPending || previewRows.length === 0}
                onClick={() => createRun.mutate()}
              >
                {createRun.isPending ? "Creating…" : "Create draft run"}
              </Button>
            </PermissionGate>
          </div>

          {preview.isLoading ? (
            <TableSkeleton rows={6} columns={6} />
          ) : preview.isError ? (
            <ErrorState
              message="Could not preview this period."
              onRetry={() => preview.refetch()}
            />
          ) : previewRows.length === 0 ? (
            <EmptyState
              title="No assets in use"
              description="Add assets to the register before running depreciation."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-28">Code</TableHead>
                    <TableHead>Asset</TableHead>
                    <TableHead className="w-44">Method</TableHead>
                    <TableHead className="text-end">Opening</TableHead>
                    <TableHead className="text-end">Charge</TableHead>
                    <TableHead className="text-end">Net book value</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {previewRows.map((row) => (
                    <TableRow key={row.asset_id}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.method ?? "—"}
                      </TableCell>
                      <TableCell className="text-end text-muted-foreground">
                        <MoneyDisplay amount={row.opening_accumulated} />
                      </TableCell>
                      <TableCell className="text-end">
                        {row.reason ? (
                          // Say why, rather than showing a bare zero.
                          <span className="text-xs text-muted-foreground">
                            {CHARGE_REASON_LABEL[row.reason] ?? row.reason}
                          </span>
                        ) : (
                          <MoneyDisplay amount={row.amount} className="font-medium" />
                        )}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.net_book_value} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={4}>Total charge</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={preview.data?.total} />
                    </TableCell>
                    <TableCell />
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Runs</CardTitle>
        </CardHeader>
        <CardContent>
          {runs.isLoading ? (
            <TableSkeleton rows={4} columns={5} />
          ) : runs.isError ? (
            <ErrorState
              message="Could not load depreciation runs."
              onRetry={() => runs.refetch()}
            />
          ) : (runs.data?.results.length ?? 0) === 0 ? (
            <EmptyState
              title="No runs yet"
              description="Preview a period above and create the first draft run."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-56">Period</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="w-36">Journal</TableHead>
                    <TableHead className="text-end">Total</TableHead>
                    <TableHead className="w-40" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {runs.data?.results.map((run) => (
                    <TableRow key={run.id}>
                      <TableCell className="tabular-figures">
                        {run.period_start} → {run.period_end}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={run.status === "posted" ? "default" : "outline"}
                        >
                          {run.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {run.journal_entry_number ?? "—"}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={run.total} />
                      </TableCell>
                      <TableCell className="space-x-1 text-end">
                        {run.status === "draft" ? (
                          <>
                            <PermissionGate
                              module="fixedassets.depreciation"
                              action="approve"
                            >
                              <Button
                                size="sm"
                                disabled={postRun.isPending}
                                onClick={() => postRun.mutate(run.id)}
                              >
                                Post
                              </Button>
                            </PermissionGate>
                            <PermissionGate
                              module="fixedassets.depreciation"
                              action="delete"
                            >
                              <Button
                                size="sm"
                                variant="ghost"
                                disabled={deleteRun.isPending}
                                onClick={() => deleteRun.mutate(run.id)}
                              >
                                Discard
                              </Button>
                            </PermissionGate>
                          </>
                        ) : null}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
