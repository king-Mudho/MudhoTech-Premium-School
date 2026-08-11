"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download } from "lucide-react";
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
import { payrollService } from "@/services/payroll";
import {
  RUN_STATUS_LABEL,
  SKIP_REASON_LABEL,
  type PayrollRunStatus,
} from "@/types/payroll";

const STATUS_VARIANT: Record<PayrollRunStatus, "default" | "secondary" | "outline"> = {
  draft: "outline",
  approved: "secondary",
  paid: "default",
};

function monthStart() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-01`;
}

function monthEnd() {
  const now = new Date();
  const last = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  return last.toISOString().slice(0, 10);
}

export default function PayrollRunsPage() {
  const queryClient = useQueryClient();
  const [periodStart, setPeriodStart] = useState(monthStart());
  const [periodEnd, setPeriodEnd] = useState(monthEnd());
  const [selectedRun, setSelectedRun] = useState<number | null>(null);
  const [skipped, setSkipped] = useState<
    { staff: number; name: string; reason: string }[]
  >([]);

  const runs = useQuery({
    queryKey: ["payroll", "runs"],
    queryFn: () => payrollService.listRuns({ page_size: 50 }),
  });

  const register = useQuery({
    queryKey: ["payroll", "register", selectedRun],
    queryFn: () => payrollService.register(selectedRun as number),
    enabled: selectedRun !== null,
  });

  const createRun = useMutation({
    mutationFn: () =>
      payrollService.createRun({ period_start: periodStart, period_end: periodEnd }),
    onSuccess: (run) => {
      toast.success(`${run.name} created.`);
      void queryClient.invalidateQueries({ queryKey: ["payroll"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not create the run."
      ),
  });

  const generate = useMutation({
    mutationFn: (id: number) => payrollService.generate(id),
    onSuccess: (result, id) => {
      toast.success(`${result.generated.length} payslips computed.`);
      // Who was left out, and why — never a silent skip.
      setSkipped(result.skipped);
      setSelectedRun(id);
      void queryClient.invalidateQueries({ queryKey: ["payroll"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not generate payslips."
      ),
  });

  const approve = useMutation({
    mutationFn: (id: number) => payrollService.approve(id),
    onSuccess: (run) => {
      toast.success(`${run.name} approved and posted as ${run.journal_entry_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["payroll"] });
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not approve the run."
      ),
  });

  const pay = useMutation({
    mutationFn: (id: number) => payrollService.pay(id),
    onSuccess: (run) => {
      toast.success(`${run.name} marked paid.`);
      void queryClient.invalidateQueries({ queryKey: ["payroll"] });
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Could not pay the run."),
  });

  const rows = runs.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Payroll"
        description="Every figure on a payslip is computed from the salary structure in force. Nothing is entered by hand."
        crumbs={[{ label: "Payroll" }, { label: "Runs" }]}
      />

      <Card className="mb-6">
        <CardHeader className="pb-3">
          <CardTitle className="text-base">New run</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="pr-from">Period start</Label>
              <Input
                id="pr-from"
                type="date"
                className="w-44"
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="pr-to">Period end</Label>
              <Input
                id="pr-to"
                type="date"
                className="w-44"
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
              />
            </div>
            <PermissionGate module="payroll.run" action="add">
              <Button disabled={createRun.isPending} onClick={() => createRun.mutate()}>
                {createRun.isPending ? "Creating…" : "Create run"}
              </Button>
            </PermissionGate>
          </div>
        </CardContent>
      </Card>

      {skipped.length > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <AlertTriangle className="size-4 text-amber-500" aria-hidden />
              {skipped.length} not paid
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-1 text-sm">
              {skipped.map((entry) => (
                <li key={entry.staff} className="flex gap-2">
                  <span className="font-medium">{entry.name}</span>
                  <span className="text-muted-foreground">
                    {SKIP_REASON_LABEL[entry.reason] ?? entry.reason}
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      <Card className="mb-6">
        <CardContent className="pt-6">
          {runs.isLoading ? (
            <TableSkeleton rows={5} columns={5} />
          ) : runs.isError ? (
            <ErrorState
              message="Could not load payroll runs."
              onRetry={() => runs.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No payroll runs"
              description="Create the first run for this month."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Period</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="w-28 text-end">Payslips</TableHead>
                    <TableHead className="text-end">Net pay</TableHead>
                    <TableHead className="w-64" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((run) => (
                    <TableRow key={run.id}>
                      <TableCell>
                        <button
                          type="button"
                          className="font-medium underline-offset-4 hover:underline"
                          onClick={() => setSelectedRun(run.id)}
                        >
                          {run.name}
                        </button>
                        {run.journal_entry_number ? (
                          <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                            {run.journal_entry_number}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell>
                        <Badge variant={STATUS_VARIANT[run.status]}>
                          {RUN_STATUS_LABEL[run.status]}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {run.payslip_count}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={run.total_net} />
                      </TableCell>
                      <TableCell className="space-x-1 text-end">
                        {run.status === "draft" ? (
                          <>
                            <PermissionGate module="payroll.run" action="change">
                              <Button
                                size="sm"
                                variant="ghost"
                                disabled={generate.isPending}
                                onClick={() => generate.mutate(run.id)}
                              >
                                Generate
                              </Button>
                            </PermissionGate>
                            <PermissionGate module="payroll.run" action="approve">
                              <Button
                                size="sm"
                                disabled={approve.isPending || run.payslip_count === 0}
                                onClick={() => approve.mutate(run.id)}
                              >
                                Approve
                              </Button>
                            </PermissionGate>
                          </>
                        ) : run.status === "approved" ? (
                          <PermissionGate module="payroll.run" action="approve">
                            <Button
                              size="sm"
                              disabled={pay.isPending}
                              onClick={() => pay.mutate(run.id)}
                            >
                              Mark paid
                            </Button>
                          </PermissionGate>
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

      {selectedRun !== null ? (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="text-base">
              Register — {register.data?.run ?? "…"}
            </CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={payrollService.registerCsvUrl(selectedRun)}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            {register.isLoading ? (
              <TableSkeleton rows={6} columns={6} />
            ) : register.isError ? (
              <ErrorState
                message="Could not load the register."
                onRetry={() => register.refetch()}
              />
            ) : (register.data?.rows.length ?? 0) === 0 ? (
              <EmptyState
                title="No payslips"
                description="Generate payslips for this run."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Payslip</TableHead>
                      <TableHead>Employee</TableHead>
                      <TableHead className="text-end">Gross</TableHead>
                      <TableHead className="text-end">Deductions</TableHead>
                      <TableHead className="text-end">Leave</TableHead>
                      <TableHead className="text-end">Net pay</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {register.data?.rows.map((row) => (
                      <TableRow key={row.number}>
                        <TableCell className="tabular-figures font-medium">
                          {row.number}
                        </TableCell>
                        <TableCell>
                          {row.staff}
                          <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                            {row.employee_id}
                          </span>
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={row.gross_earnings} />
                        </TableCell>
                        <TableCell className="text-end text-muted-foreground">
                          <MoneyDisplay amount={row.total_deductions} />
                        </TableCell>
                        <TableCell className="text-end text-muted-foreground">
                          <MoneyDisplay amount={row.leave_deduction} />
                        </TableCell>
                        <TableCell className="text-end font-medium">
                          <MoneyDisplay amount={row.net_pay} />
                        </TableCell>
                      </TableRow>
                    ))}
                    <TableRow className="border-t-2 font-medium">
                      <TableCell colSpan={2}>Total</TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={register.data?.totals.gross_earnings} />
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={register.data?.totals.total_deductions} />
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={register.data?.totals.leave_deduction} />
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={register.data?.totals.net_pay} />
                      </TableCell>
                    </TableRow>
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}
    </>
  );
}
