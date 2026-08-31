"use client";

/**
 * The cash flow statement.
 *
 * ★ The banner is the point. This statement says whether it ties back to the
 * cash accounts, and when it does not it names the accounts to classify.
 * Legacy's statements printed their totals and compared nothing — its trial
 * balance printed a debit total and a credit total side by side and never asked
 * whether they were equal.
 */

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState, TableSkeleton } from "@/components/shared/states";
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
import type { AccountLine } from "@/types/reporting";

function money(value: string) {
  const n = Number(value);
  return n.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function Row({
  label,
  amount,
  bold = false,
  indent = false,
}: {
  label: string;
  amount: string;
  bold?: boolean;
  indent?: boolean;
}) {
  return (
    <TableRow className={bold ? "font-medium" : undefined}>
      <TableCell className={indent ? "ps-8" : undefined}>{label}</TableCell>
      <TableCell className="text-end tabular-figures">{money(amount)}</TableCell>
    </TableRow>
  );
}

export default function CashFlowPage() {
  const year = new Date().getFullYear();
  const [dateFrom, setDateFrom] = useState(`${year}-01-01`);
  const [dateTo, setDateTo] = useState(`${year}-12-31`);

  const params = { date_from: dateFrom, date_to: dateTo };
  const statement = useQuery({
    queryKey: ["reporting", "cash-flow", params],
    queryFn: () => reportingService.cashFlow(params),
    enabled: dateFrom !== "" && dateTo !== "",
  });

  const data = statement.data;

  return (
    <>
      <PageHeader
        title="Cash Flow Statement"
        description="Where the cash went, by the indirect method."
        crumbs={[{ label: "Reports" }, { label: "Cash Flow" }]}
      />

      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="space-y-2">
            <Label htmlFor="cf-from">From</Label>
            <Input
              id="cf-from"
              type="date"
              className="w-44"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="cf-to">To</Label>
            <Input
              id="cf-to"
              type="date"
              className="w-44"
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </div>
          <Button variant="outline" asChild>
            <a href={reportingService.cashFlowCsvUrl(params)}>
              <Download className="size-4" aria-hidden /> Export
            </a>
          </Button>
        </CardContent>
      </Card>

      {statement.isLoading ? (
        <TableSkeleton rows={10} columns={2} />
      ) : statement.isError ? (
        <ErrorState
          message="Could not produce the cash flow statement."
          onRetry={() => statement.refetch()}
        />
      ) : data ? (
        <>
          <Card
            className={`mb-6 ${data.reconciles ? "" : "border-destructive/60"}`}
          >
            <CardContent className="pt-6">
              <div className="flex items-start gap-3">
                {data.reconciles ? (
                  <CheckCircle2 className="mt-0.5 size-5 shrink-0" aria-hidden />
                ) : (
                  <AlertTriangle
                    className="mt-0.5 size-5 shrink-0 text-destructive"
                    aria-hidden
                  />
                )}
                <div>
                  <p className="font-medium">
                    {data.reconciles
                      ? "This statement ties to the cash accounts."
                      : `This statement does not tie — a difference of ${money(data.difference)}.`}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    Cash moved {money(data.movement)} across {data.cash_accounts}{" "}
                    account{data.cash_accounts === 1 ? "" : "s"}; this statement
                    explains {money(data.explained)}.
                  </p>
                  {data.unclassified.length > 0 ? (
                    <div className="mt-3">
                      <p className="text-sm font-medium">
                        These accounts moved but have no cash-flow section:
                      </p>
                      <ul className="mt-1 space-y-1 text-sm text-muted-foreground">
                        {data.unclassified.map((row) => (
                          <li key={row.code}>
                            {row.code} {row.name} — {money(row.amount)}. {row.hint}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">
                {data.date_from} to {data.date_to}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Line</TableHead>
                      <TableHead className="w-40 text-end">Amount</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    <Row label="Operating activities" amount="0" bold />
                    <Row
                      label="Surplus for the period"
                      amount={data.operating.surplus}
                      indent
                    />
                    {data.operating.non_cash_charges.map((row: AccountLine) => (
                      <Row
                        key={row.code}
                        label={`Add back ${row.name}`}
                        amount={row.amount}
                        indent
                      />
                    ))}
                    {data.operating.working_capital_assets.map((row) => (
                      <Row
                        key={row.code}
                        label={`Movement in ${row.name}`}
                        amount={String(-Number(row.amount))}
                        indent
                      />
                    ))}
                    {data.operating.working_capital_liabilities.map((row) => (
                      <Row
                        key={row.code}
                        label={`Movement in ${row.name}`}
                        amount={String(-Number(row.amount))}
                        indent
                      />
                    ))}
                    <Row
                      label="Net cash from operating activities"
                      amount={data.operating.total}
                      bold
                    />

                    <Row label="Investing activities" amount="0" bold />
                    {data.investing.rows.map((row) => (
                      <Row
                        key={row.code}
                        label={row.name}
                        amount={row.amount}
                        indent
                      />
                    ))}
                    <Row
                      label="Net cash from investing activities"
                      amount={data.investing.total}
                      bold
                    />

                    <Row label="Financing activities" amount="0" bold />
                    {data.financing.rows.map((row) => (
                      <Row
                        key={row.code}
                        label={row.name}
                        amount={row.amount}
                        indent
                      />
                    ))}
                    <Row
                      label="Net cash from financing activities"
                      amount={data.financing.total}
                      bold
                    />

                    <Row label="Cash at the start" amount={data.opening_cash} />
                    <Row label="Movement" amount={data.movement} />
                    <Row
                      label="Cash at the end"
                      amount={data.closing_cash}
                      bold
                    />
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>
        </>
      ) : null}
    </>
  );
}
