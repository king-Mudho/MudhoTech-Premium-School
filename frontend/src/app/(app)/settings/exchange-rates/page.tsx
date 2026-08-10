"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { RecordRateDialog } from "@/features/currency/record-rate-dialog";
import { currencyService } from "@/services/currency";

function today() {
  return new Date().toISOString().slice(0, 10);
}

const ISSUE_LABEL: Record<string, string> = {
  no_rate: "No rate",
  stale_gap: "Long gap",
  stale_current: "Stale",
};

export default function ExchangeRatesPage() {
  const [onDate, setOnDate] = useState(today());
  const [historyCurrency, setHistoryCurrency] = useState("all");

  const current = useQuery({
    queryKey: ["currency", "current-rates", onDate],
    queryFn: () => currencyService.currentRates(onDate),
  });

  const currencies = useQuery({
    queryKey: ["currency", "currencies"],
    queryFn: () => currencyService.listCurrencies({ page_size: 100 }),
  });

  const history = useQuery({
    queryKey: ["currency", "rate-history", historyCurrency],
    queryFn: () =>
      currencyService.rateHistory(
        historyCurrency === "all" ? undefined : historyCurrency
      ),
  });

  const integrity = useQuery({
    queryKey: ["currency", "rate-integrity"],
    queryFn: () => currencyService.rateIntegrity(),
  });

  const issues = integrity.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Exchange Rates"
        description="One rate per currency per day, quoted against the base. Rates are append-only, so past reports stay reproducible."
        crumbs={[{ label: "Settings" }, { label: "Exchange Rates" }]}
        actions={
          <PermissionGate module="administration.exchange_rate" action="add">
            <RecordRateDialog />
          </PermissionGate>
        }
      />

      {issues.length > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <AlertTriangle className="size-4 text-amber-500" aria-hidden />
              Rate health — {issues.length}{" "}
              {issues.length === 1 ? "issue" : "issues"}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <ul className="space-y-2 text-sm">
              {issues.map((issue, index) => (
                <li
                  key={`${issue.currency}-${issue.issue}-${index}`}
                  className="flex flex-wrap items-baseline gap-2"
                >
                  <Badge variant="outline" className="tabular-figures">
                    {issue.currency}
                  </Badge>
                  <span className="font-medium">
                    {ISSUE_LABEL[issue.issue] ?? issue.issue}
                  </span>
                  <span className="text-muted-foreground">{issue.detail}</span>
                </li>
              ))}
            </ul>
            <Button variant="outline" size="sm" asChild>
              <a href={currencyService.rateIntegrityCsvUrl()}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardContent>
        </Card>
      ) : null}

      <Card className="mb-6">
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Rates in force</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="rates-on">On date</Label>
              <Input
                id="rates-on"
                type="date"
                className="w-48"
                value={onDate}
                onChange={(event) => setOnDate(event.target.value)}
              />
            </div>
            <Button variant="outline" asChild>
              <a href={currencyService.currentRatesCsvUrl(onDate)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {current.isLoading ? (
            <TableSkeleton rows={4} columns={4} />
          ) : current.isError ? (
            <ErrorState
              message="Could not load the rate schedule."
              onRetry={() => current.refetch()}
            />
          ) : (current.data?.results.length ?? 0) === 0 ? (
            <EmptyState
              title="No currencies"
              description="Add currencies under Settings → Currencies first."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24">Currency</TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead className="text-end">
                      Units per 1 {current.data?.base_currency}
                    </TableHead>
                    <TableHead className="w-40">Effective from</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {current.data?.results.map((row) => (
                    <TableRow key={row.currency}>
                      <TableCell className="tabular-figures font-medium">
                        {row.currency}
                        {row.is_base ? (
                          <Badge className="ms-2" variant="secondary">
                            Base
                          </Badge>
                        ) : null}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.missing ? (
                          <span className="text-amber-600 dark:text-amber-500">
                            No rate
                          </span>
                        ) : (
                          row.rate
                        )}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.is_base ? "—" : (row.effective_from ?? "—")}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Rate history</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="hist-currency">Currency</Label>
              <Select value={historyCurrency} onValueChange={setHistoryCurrency}>
                <SelectTrigger id="hist-currency" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All currencies</SelectItem>
                  {currencies.data?.results
                    .filter((currency) => !currency.is_base)
                    .map((currency) => (
                      <SelectItem key={currency.id} value={currency.code}>
                        {currency.code} — {currency.name}
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            </div>
            <Button variant="outline" asChild>
              <a
                href={currencyService.rateHistoryCsvUrl(
                  historyCurrency === "all" ? undefined : historyCurrency
                )}
              >
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {history.isLoading ? (
            <TableSkeleton rows={5} columns={5} />
          ) : history.isError ? (
            <ErrorState
              message="Could not load rate history."
              onRetry={() => history.refetch()}
            />
          ) : (history.data?.results.length ?? 0) === 0 ? (
            <EmptyState
              title="No rates recorded"
              description="Record the first rate to start the history."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24">Currency</TableHead>
                    <TableHead className="text-end">Rate</TableHead>
                    <TableHead className="w-40">Effective from</TableHead>
                    <TableHead className="w-40">Source</TableHead>
                    <TableHead>Note</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {history.data?.results.map((row, index) => (
                    <TableRow key={`${row.currency}-${row.effective_from}-${index}`}>
                      <TableCell className="tabular-figures font-medium">
                        {row.currency}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.rate}
                      </TableCell>
                      <TableCell className="tabular-figures">
                        {row.effective_from}
                      </TableCell>
                      <TableCell className="capitalize text-muted-foreground">
                        {row.source}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.note || "—"}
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
