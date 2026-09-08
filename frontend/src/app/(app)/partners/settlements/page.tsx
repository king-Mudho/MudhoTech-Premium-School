"use client";

/**
 * Receipts from customers and payments to suppliers.
 *
 * ★ One screen for both directions, because they are the same act seen from two
 * sides — and legacy's `customer_statement` and `supplier_statement` were two
 * tables holding the same shape of row, kept in step by hand.
 *
 * The `allocations` column is what makes a settlement a settlement rather than a
 * lump of money: it says which invoices this covers. A settlement with no
 * allocation is an unapplied credit, which is a real state and is shown as one.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowDownLeft, ArrowUpRight, Search } from "lucide-react";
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
import { partnersService } from "@/services/partners";

const ALL = "all";

export default function PartnerSettlementsPage() {
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState(ALL);
  const [page, setPage] = useState(1);

  const settlements = useQuery({
    queryKey: ["partners", "settlements", search, kind, page],
    queryFn: () =>
      partnersService.listSettlements({
        search: search || undefined,
        kind: kind === ALL ? undefined : kind,
        page,
      }),
    placeholderData: keepPreviousData,
  });

  const rows = settlements.data?.results ?? [];
  const totalPages = settlements.data?.total_pages ?? 1;

  return (
    <>
      <PageHeader
        title="Receipts & Payments"
        description="Money in from customers, money out to suppliers, and what each one settles."
        crumbs={[{ label: "Customers & Suppliers" }, { label: "Receipts & Payments" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="settlement-search">Search</Label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="settlement-search"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Number, partner or reference"
                  className="w-72 ps-8"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="settlement-kind">Direction</Label>
              <Select
                value={kind}
                onValueChange={(value) => {
                  setKind(value);
                  setPage(1);
                }}
              >
                <SelectTrigger id="settlement-kind" className="w-52">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>Both directions</SelectItem>
                  <SelectItem value="receipt">Received from customers</SelectItem>
                  <SelectItem value="payment">Paid to suppliers</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {settlements.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : settlements.isError ? (
            <ErrorState
              message="Could not load settlements."
              onRetry={() => settlements.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No settlements"
              description="Settle a trade invoice to record money in or out."
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Number</TableHead>
                      <TableHead className="w-36">Direction</TableHead>
                      <TableHead>Partner</TableHead>
                      <TableHead className="w-32">Date</TableHead>
                      <TableHead className="text-end">Amount</TableHead>
                      <TableHead>Settles</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((settlement) => (
                      <TableRow key={settlement.id}>
                        <TableCell className="tabular-figures font-medium">
                          {settlement.number}
                        </TableCell>
                        <TableCell>
                          <span className="inline-flex items-center gap-1">
                            {settlement.kind === "receipt" ? (
                              <ArrowDownLeft
                                className="size-4 text-emerald-600"
                                aria-hidden
                              />
                            ) : (
                              <ArrowUpRight
                                className="size-4 text-muted-foreground"
                                aria-hidden
                              />
                            )}
                            {settlement.kind === "receipt" ? "Received" : "Paid"}
                          </span>
                        </TableCell>
                        <TableCell>{settlement.partner_name}</TableCell>
                        <TableCell className="tabular-figures">
                          {settlement.settled_on}
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={settlement.amount} />
                        </TableCell>
                        <TableCell>
                          {settlement.allocations.length === 0 ? (
                            <Badge variant="secondary">Unapplied</Badge>
                          ) : (
                            <span className="flex flex-wrap gap-1">
                              {settlement.allocations.map((allocation) => (
                                <Badge key={allocation.id} variant="outline">
                                  {allocation.invoice_number}
                                </Badge>
                              ))}
                            </span>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {settlements.data?.count} settlement
                  {settlements.data?.count === 1 ? "" : "s"}
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                  >
                    Previous
                  </Button>
                  <span className="tabular-figures">
                    Page {page} of {totalPages}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}
