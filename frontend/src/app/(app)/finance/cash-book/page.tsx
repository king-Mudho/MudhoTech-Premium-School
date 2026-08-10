"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { financeService } from "@/services/finance";

export default function CashBookPage() {
  const [accountId, setAccountId] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const accounts = useQuery({
    queryKey: ["finance", "cash-accounts"],
    queryFn: () =>
      financeService.listAccounts({ is_cash_account: true, is_active: true, page_size: 100 }),
  });

  const params = { date_from: dateFrom || undefined, date_to: dateTo || undefined };
  const showingAll = accountId === "all";

  const position = useQuery({
    queryKey: ["finance", "cash-position", params],
    queryFn: () => financeService.cashPosition(params),
    enabled: showingAll,
  });

  const book = useQuery({
    queryKey: ["finance", "cash-book", accountId, params],
    queryFn: () => financeService.cashBook(Number(accountId), params),
    enabled: !showingAll,
  });

  const active = showingAll ? position : book;

  return (
    <>
      <PageHeader
        title="Cash Book"
        description="The ledger filtered to cash and bank accounts. Running balances are computed, never stored."
        crumbs={[{ label: "Finance" }, { label: "Cash Book" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="cb-account">Account</Label>
              <Select value={accountId} onValueChange={setAccountId}>
                <SelectTrigger id="cb-account" className="w-72">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All — cash position</SelectItem>
                  {accounts.data?.results.map((account) => (
                    <SelectItem key={account.id} value={String(account.id)}>
                      {account.code} — {account.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="cb-from">From</Label>
              <Input
                id="cb-from"
                type="date"
                className="w-44"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="cb-to">To</Label>
              <Input
                id="cb-to"
                type="date"
                className="w-44"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
              />
            </div>
            <Button variant="outline" asChild>
              <a
                href={financeService.cashBookCsvUrl({
                  ...params,
                  account: showingAll ? undefined : accountId,
                })}
              >
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {active.isLoading ? (
            <TableSkeleton rows={8} columns={showingAll ? 4 : 6} />
          ) : active.isError ? (
            <ErrorState
              message="Could not load the cash book."
              onRetry={() => active.refetch()}
            />
          ) : showingAll ? (
            (position.data?.rows.length ?? 0) === 0 ? (
              <EmptyState
                title="No cash accounts"
                description="Mark an account as a cash or bank account in the chart of accounts."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-24">Code</TableHead>
                      <TableHead>Account</TableHead>
                      <TableHead className="w-24">Type</TableHead>
                      <TableHead className="text-end">Balance</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {position.data?.rows.map((row) => (
                      <TableRow key={row.code}>
                        <TableCell className="tabular-figures font-medium">
                          {row.code}
                        </TableCell>
                        <TableCell>{row.name}</TableCell>
                        <TableCell>
                          <Badge variant="outline">
                            {row.is_bank_account ? "Bank" : "Cash"}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={row.balance} />
                        </TableCell>
                      </TableRow>
                    ))}
                    <TableRow className="border-t-2 font-medium">
                      <TableCell colSpan={3}>Total</TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={position.data?.total} />
                      </TableCell>
                    </TableRow>
                  </TableBody>
                </Table>
              </div>
            )
          ) : (book.data?.rows.length ?? 0) === 0 ? (
            <EmptyState
              title="No movements"
              description="Nothing has been posted to this account in this range."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-28">Date</TableHead>
                    <TableHead className="w-32">Entry</TableHead>
                    <TableHead>Narration</TableHead>
                    <TableHead className="text-end">Debit</TableHead>
                    <TableHead className="text-end">Credit</TableHead>
                    <TableHead className="text-end">Balance</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow className="text-muted-foreground">
                    <TableCell colSpan={5}>Opening balance</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={book.data?.opening_balance} />
                    </TableCell>
                  </TableRow>
                  {book.data?.rows.map((row, index) => (
                    <TableRow key={`${row.entry}-${index}`}>
                      <TableCell className="tabular-figures">{row.date}</TableCell>
                      <TableCell className="tabular-figures">{row.entry}</TableCell>
                      <TableCell>{row.narration}</TableCell>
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
                      <TableCell className="text-end font-medium">
                        <MoneyDisplay amount={row.balance} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={5}>Closing balance</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={book.data?.closing_balance} />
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
