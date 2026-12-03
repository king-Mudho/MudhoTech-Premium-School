"use client";

/**
 * The financial statement pack.
 *
 * ★ The checks panel is what legacy had no equivalent of. Its trial balance
 * printed a debit total and a credit total side by side and never compared
 * them; its balance sheet computed assets and liabilities-plus-equity
 * independently and never compared those either.
 */

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Printer, XCircle } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState, TableSkeleton } from "@/components/shared/states";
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
import { reportingService } from "@/services/reporting";
import { formatDecimal as money } from "@/lib/format-decimal.mjs";

interface Row {
  code: string;
  name: string;
  amount: string;
}

function Section({ title, rows, total }: { title: string; rows: Row[]; total: unknown }) {
  return (
    <div className="overflow-x-auto rounded-md border">
      <Table className="financial">
        <TableHeader>
          <TableRow>
            <TableHead>{title}</TableHead>
            <TableHead className="w-36 text-end">Amount</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.length === 0 ? (
            <TableRow>
              <TableCell colSpan={2} className="text-muted-foreground">
                Nothing in this period.
              </TableCell>
            </TableRow>
          ) : (
            rows.map((row) => (
              <TableRow key={row.code}>
                <TableCell>
                  {row.code} {row.name}
                </TableCell>
                <TableCell className="text-end tabular-figures">
                  {money(row.amount)}
                </TableCell>
              </TableRow>
            ))
          )}
          <TableRow className="font-medium">
            <TableCell>Total</TableCell>
            <TableCell className="text-end tabular-figures">
              {money(total)}
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>
  );
}

export default function StatementPackPage() {
  const year = new Date().getFullYear();
  const [dateFrom, setDateFrom] = useState(`${year}-01-01`);
  const [dateTo, setDateTo] = useState(`${year}-12-31`);

  const params = { date_from: dateFrom, date_to: dateTo };
  const pack = useQuery({
    queryKey: ["reporting", "statements", params],
    queryFn: () => reportingService.statements(params),
    enabled: dateFrom !== "" && dateTo !== "",
  });

  const data = pack.data;
  const income = (data?.income_statement ?? {}) as Record<string, unknown>;
  const balance = (data?.balance_sheet ?? {}) as Record<string, unknown>;

  return (
    <>
      <PageHeader
        title="Financial Statements"
        description="Income statement, balance sheet and reconciliation checks for a selected period."
        crumbs={[{ label: "Reports" }, { label: "Financial Statements" }]}
      />

      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="space-y-2">
            <Label htmlFor="sp-from">From</Label>
            <Input
              id="sp-from"
              type="date"
              className="w-44"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="sp-to">To</Label>
            <Input
              id="sp-to"
              type="date"
              className="w-44"
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </div>
          <Button variant="outline" disabled={!data || pack.isFetching} onClick={() => window.print()}><Printer className="size-4" aria-hidden /> Print statements</Button>
        </CardContent>
      </Card>

      {pack.isLoading ? (
        <TableSkeleton rows={10} columns={2} />
      ) : pack.isError ? (
        <ErrorState
          message="Could not produce the statements."
          onRetry={() => pack.refetch()}
        />
      ) : data ? (
        <div className="print-region space-y-6">
          <div className="hidden print:block"><h1 className="text-xl font-semibold">Financial statements</h1><p>Period: {dateFrom} to {dateTo}</p><p>Amounts in the school&apos;s base currency.</p></div>
          <Card className={data.consistent ? "" : "border-destructive/60"}>
            <CardHeader className="flex-row items-center gap-2 space-y-0">
              {data.consistent ? (
                <CheckCircle2 className="size-5" aria-hidden />
              ) : (
                <AlertTriangle
                  className="size-5 text-destructive"
                  aria-hidden
                />
              )}
              <CardTitle className="text-base">
                {data.consistent
                  ? "These statements agree with each other"
                  : "These statements do not agree"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="space-y-3">
                {data.checks.map((check) => (
                  <li key={check.name} className="flex items-start gap-2">
                    {check.passed ? (
                      <CheckCircle2
                        className="mt-0.5 size-4 shrink-0 text-muted-foreground"
                        aria-hidden
                      />
                    ) : (
                      <XCircle
                        className="mt-0.5 size-4 shrink-0 text-destructive"
                        aria-hidden
                      />
                    )}
                    <div>
                      <p className="text-sm font-medium">
                        {check.name}{" "}
                        {check.passed ? null : (
                          <Badge variant="destructive" className="ms-1">
                            {money(check.expected)} vs {money(check.actual)}
                          </Badge>
                        )}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {check.note}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Income Statement · surplus {money(income.surplus)}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <Section
                  title="Income"
                  rows={(income.income ?? []) as Row[]}
                  total={income.total_income}
                />
                <Section
                  title="Expenses"
                  rows={(income.expenses ?? []) as Row[]}
                  total={income.total_expenses}
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Balance Sheet · as at {dateTo}
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <Section
                  title="Assets"
                  rows={(balance.assets ?? []) as Row[]}
                  total={balance.total_assets}
                />
                <Section
                  title="Liabilities"
                  rows={(balance.liabilities ?? []) as Row[]}
                  total={balance.total_liabilities}
                />
                <Section
                  title="Equity"
                  rows={(balance.equity ?? []) as Row[]}
                  total={balance.total_equity}
                />
                <p className="text-sm text-muted-foreground">
                  Retained surplus {money(balance.retained_surplus)} · Total
                  liabilities and equity{" "}
                  {money(balance.total_liabilities_and_equity)}
                </p>
              </CardContent>
            </Card>
          </div>
        </div>
      ) : null}
    </>
  );
}
