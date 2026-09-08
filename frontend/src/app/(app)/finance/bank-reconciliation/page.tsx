"use client";

/**
 * Bank reconciliation.
 *
 * ★ Legacy's `bank_reconciliation` table exists and holds nothing, in every
 * source examined. That is not surprising: reconciling requires a ledger to
 * reconcile *to*, and legacy's `journal` and `cashbook` are both empty against
 * 127 real payments. There was nothing on the book side to tick off.
 *
 * The figure that matters on this screen is `difference`. A reconciliation that
 * does not come to zero is not finished, and the model refuses to complete one
 * that does not — so the number is shown, not buried.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/services/client";
import { financeService } from "@/services/finance";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function BankReconciliationPage() {
  const queryClient = useQueryClient();
  const [openId, setOpenId] = useState<number | null>(null);

  const reconciliations = useQuery({
    queryKey: ["finance", "reconciliations"],
    queryFn: () => financeService.listReconciliations({ page_size: 50 }),
  });

  const summary = useQuery({
    queryKey: ["finance", "reconciliation", openId],
    queryFn: () => financeService.reconciliationSummary(openId as number),
    enabled: openId !== null,
  });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["finance"] });
  }

  const clear = useMutation({
    mutationFn: ({ id, line }: { id: number; line: number }) =>
      financeService.clearLine(id, line),
    onSuccess: refresh,
    onError: (error) => toast.error(message(error, "Could not clear that line.")),
  });

  const complete = useMutation({
    mutationFn: (id: number) => financeService.completeReconciliation(id),
    onSuccess: () => {
      toast.success("Reconciled.");
      refresh();
    },
    onError: (error) =>
      toast.error(
        message(
          error,
          "Could not complete. A reconciliation only closes when the difference is zero."
        )
      ),
  });

  const rows = reconciliations.data?.results ?? [];
  const detail = summary.data;

  return (
    <>
      <PageHeader
        title="Bank Reconciliation"
        description="Tick the ledger against the statement. It closes only at zero."
        crumbs={[{ label: "Finance" }, { label: "Bank Reconciliation" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          {reconciliations.isLoading ? (
            <TableSkeleton rows={5} columns={5} />
          ) : reconciliations.isError ? (
            <ErrorState
              message="Could not load reconciliations."
              onRetry={() => reconciliations.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No reconciliations"
              description="Open one against a bank account and a statement date to begin."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Account</TableHead>
                    <TableHead className="w-36">Statement date</TableHead>
                    <TableHead className="text-end">Statement balance</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="w-24" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell>
                        <span className="tabular-figures text-muted-foreground">
                          {row.account_code}
                        </span>{" "}
                        {row.account_name}
                      </TableCell>
                      <TableCell className="tabular-figures">
                        {row.statement_date}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.statement_balance} />
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={row.status === "completed" ? "default" : "secondary"}
                        >
                          {row.status}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <Button
                          size="sm"
                          variant={openId === row.id ? "secondary" : "outline"}
                          onClick={() => setOpenId(openId === row.id ? null : row.id)}
                        >
                          {openId === row.id ? "Close" : "Open"}
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {openId !== null ? (
        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
            <CardTitle className="text-base">
              {detail
                ? `${detail.account.code} ${detail.account.name} — ${detail.statement_date}`
                : "Loading"}
            </CardTitle>
            {detail ? (
              <div className="flex items-center gap-3">
                {detail.reconciled ? (
                  <span className="inline-flex items-center gap-1 text-sm text-emerald-600">
                    <CheckCircle2 className="size-4" aria-hidden />
                    Difference is zero
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-sm text-destructive">
                    <XCircle className="size-4" aria-hidden />
                    Out by <MoneyDisplay amount={detail.difference} />
                  </span>
                )}
                {detail.status === "open" ? (
                  <PermissionGate module="finance.bank_reconciliation" action="approve">
                    <Button
                      size="sm"
                      disabled={!detail.reconciled || complete.isPending}
                      onClick={() => complete.mutate(openId)}
                    >
                      Complete
                    </Button>
                  </PermissionGate>
                ) : null}
              </div>
            ) : null}
          </CardHeader>
          <CardContent className="space-y-4">
            {summary.isLoading ? (
              <TableSkeleton rows={5} columns={5} />
            ) : summary.isError ? (
              <ErrorState
                message="Could not load this reconciliation."
                onRetry={() => summary.refetch()}
              />
            ) : detail ? (
              <>
                <dl className="grid gap-4 sm:grid-cols-4">
                  <div>
                    <dt className="text-sm text-muted-foreground">Book balance</dt>
                    <dd className="font-medium">
                      <MoneyDisplay amount={detail.book_balance} />
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-muted-foreground">Uncleared</dt>
                    <dd className="font-medium">
                      <MoneyDisplay amount={detail.uncleared_total} />
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-muted-foreground">
                      Expected at bank
                    </dt>
                    <dd className="font-medium">
                      <MoneyDisplay amount={detail.expected_bank_balance} />
                    </dd>
                  </div>
                  <div>
                    <dt className="text-sm text-muted-foreground">Statement</dt>
                    <dd className="font-medium">
                      <MoneyDisplay amount={detail.statement_balance} />
                    </dd>
                  </div>
                </dl>

                {detail.uncleared.length === 0 ? (
                  <EmptyState
                    title="Nothing uncleared"
                    description={`${detail.cleared_count} lines cleared.`}
                  />
                ) : (
                  <div className="overflow-x-auto rounded-md border">
                    <Table className="financial">
                      <TableHeader>
                        <TableRow>
                          <TableHead className="w-32">Date</TableHead>
                          <TableHead className="w-32">Entry</TableHead>
                          <TableHead>Narration</TableHead>
                          <TableHead className="text-end">Debit</TableHead>
                          <TableHead className="text-end">Credit</TableHead>
                          <TableHead className="w-24" />
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {detail.uncleared.map((line) => (
                          <TableRow key={line.line_id}>
                            <TableCell className="tabular-figures">
                              {line.date}
                            </TableCell>
                            <TableCell className="tabular-figures">
                              {line.entry}
                            </TableCell>
                            <TableCell>{line.narration}</TableCell>
                            <TableCell className="text-end">
                              <MoneyDisplay amount={line.debit} />
                            </TableCell>
                            <TableCell className="text-end">
                              <MoneyDisplay amount={line.credit} />
                            </TableCell>
                            <TableCell>
                              <PermissionGate
                                module="finance.bank_reconciliation"
                                action="change"
                              >
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={
                                    detail.status !== "open" || clear.isPending
                                  }
                                  onClick={() =>
                                    clear.mutate({
                                      id: openId,
                                      line: line.line_id,
                                    })
                                  }
                                >
                                  Clear
                                </Button>
                              </PermissionGate>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}

                {detail.cleared_count > 0 ? (
                  <p className="text-sm text-muted-foreground">
                    <span className="tabular-figures">{detail.cleared_count}</span>{" "}
                    line{detail.cleared_count === 1 ? "" : "s"} cleared. A cleared
                    line leaves this list; the difference above is the only figure
                    that decides whether the reconciliation is finished.
                  </p>
                ) : null}
              </>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </>
  );
}
