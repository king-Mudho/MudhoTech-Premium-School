"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { financeService } from "@/services/finance";
import { ACCOUNT_CLASS_LABEL } from "@/types/finance";

export default function TrialBalancePage() {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const filters = {
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
  };

  const report = useQuery({
    queryKey: ["finance", "trial-balance", filters],
    queryFn: () => financeService.trialBalance(filters),
  });

  const rows = report.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Trial Balance"
        description="Every account with a movement, netted onto one side. Derived from posted journal lines — nothing else."
        crumbs={[{ label: "Finance" }, { label: "Trial Balance" }]}
      />

      {report.data && !report.data.balanced ? (
        <Card className="mb-6 border-destructive/50">
          <CardContent className="flex items-start gap-3 pt-6">
            <AlertTriangle className="mt-0.5 size-5 text-destructive" aria-hidden />
            <div className="text-sm">
              <p className="font-medium text-destructive">
                The trial balance does not balance.
              </p>
              <p className="text-muted-foreground">
                Debits and credits differ. Every entry is validated as balanced
                before posting, so this indicates data changed outside the
                application. Investigate before relying on any statement.
              </p>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="tb-from">From</Label>
              <Input
                id="tb-from"
                type="date"
                className="w-44"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="tb-to">To</Label>
              <Input
                id="tb-to"
                type="date"
                className="w-44"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
              />
            </div>
            <Button variant="outline" asChild>
              <a href={financeService.trialBalanceCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {report.isLoading ? (
            <TableSkeleton rows={8} columns={5} />
          ) : report.isError ? (
            <ErrorState
              message="Could not load the trial balance."
              onRetry={() => report.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing posted"
              description="No journal lines fall in this range."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24">Code</TableHead>
                    <TableHead>Account</TableHead>
                    <TableHead className="w-32">Class</TableHead>
                    <TableHead className="text-end">Debit</TableHead>
                    <TableHead className="text-end">Credit</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.account_id}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {ACCOUNT_CLASS_LABEL[row.account_class] ?? row.account_class}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.debit === "0.0000" ? (
                          <span className="text-muted-foreground">—</span>
                        ) : (
                          <MoneyDisplay amount={row.debit} />
                        )}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.credit === "0.0000" ? (
                          <span className="text-muted-foreground">—</span>
                        ) : (
                          <MoneyDisplay amount={row.credit} />
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={3}>Total</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={report.data?.total_debit} />
                    </TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={report.data?.total_credit} />
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
