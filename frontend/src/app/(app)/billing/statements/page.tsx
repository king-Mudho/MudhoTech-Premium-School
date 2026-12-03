"use client";

/**
 * A learner's fee statement — everything billed, everything paid, the balance.
 *
 * ★ BR-BIL-004, and the single most consequential screen in the rebuild.
 * Legacy had **two** implementations of this figure, in one model file:
 *
 *   get_outstanding_fees()  reads $amount_detail['amount'] — a key that never
 *                           exists, because payments nest under "1", "2", ...
 *                           so paid was always 0 and every parent appeared to
 *                           owe the whole term.
 *   outstandingFees()       walks the numbered keys and gets it right.
 *
 * Across the live data those two report $0 and $22,396 for the same money.
 * Which number a parent was shown depended on which menu item the bursar
 * clicked. Here `paid` is a SUM over real allocation rows, and there is one of
 * it.
 */

import { useQuery } from "@tanstack/react-query";
import { Printer, Search } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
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
import { billingService } from "@/services/billing";
import { learnersService } from "@/services/learners";

export default function BillingStatementsPage() {
  const [search, setSearch] = useState("");
  const [learnerId, setLearnerId] = useState<number | null>(null);

  const learners = useQuery({
    queryKey: ["learners", "search", search],
    queryFn: () => learnersService.list({ search, page_size: 10 }),
    enabled: search.trim().length >= 2,
  });

  const statement = useQuery({
    queryKey: ["billing", "statement", learnerId],
    queryFn: () => billingService.statement(learnerId as number),
    enabled: learnerId !== null,
  });

  const data = statement.data;

  return (
    <>
      <PageHeader
        title="Statements"
        description="What one learner has been billed and has paid. One figure, from real allocations."
        crumbs={[{ label: "Billing" }, { label: "Statements" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="space-y-2">
            <Label htmlFor="statement-search">Learner</Label>
            <div className="relative">
              <Search
                className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                aria-hidden
              />
              <Input
                id="statement-search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setLearnerId(null);
                }}
                placeholder="Name or admission number"
                className="w-96 ps-8"
              />
            </div>
          </div>

          {search.trim().length >= 2 && learnerId === null ? (
            learners.isLoading ? (
              <TableSkeleton rows={3} columns={2} />
            ) : (learners.data?.results.length ?? 0) === 0 ? (
              <p className="text-sm text-muted-foreground">
                Nobody matches that search.
              </p>
            ) : (
              <ul className="divide-y rounded-md border">
                {learners.data?.results.map((learner) => (
                  <li key={learner.id}>
                    <button
                      type="button"
                      className="flex w-full items-center justify-between px-4 py-2 text-start text-sm hover:bg-muted"
                      onClick={() => setLearnerId(learner.id)}
                    >
                      <span>{learner.full_name}</span>
                      <span className="tabular-figures text-muted-foreground">
                        {learner.admission_no}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )
          ) : null}
        </CardContent>
      </Card>

      {learnerId === null ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              title="No learner chosen"
              description="Search for a learner to see their statement."
            />
          </CardContent>
        </Card>
      ) : statement.isLoading ? (
        <Card>
          <CardContent className="pt-6">
            <TableSkeleton rows={5} columns={6} />
          </CardContent>
        </Card>
      ) : statement.isError ? (
        <Card>
          <CardContent className="pt-6">
            <ErrorState
              message="Could not load the statement."
              onRetry={() => statement.refetch()}
            />
          </CardContent>
        </Card>
      ) : data ? (
        <Card className="print-region">
          <CardHeader>
            <div className="flex items-start justify-between gap-4">
            <div><p className="mb-1 text-sm font-medium text-muted-foreground">Learner fee statement</p>
            <CardTitle className="text-base">
              {data.learner}
              <span className="ms-2 tabular-figures text-sm font-normal text-muted-foreground">
                {data.admission_no}
              </span>
            </CardTitle>
            </div>
            <Button variant="outline" size="sm" className="print:hidden" onClick={() => window.print()}><Printer className="size-4" aria-hidden /> Print statement</Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm text-muted-foreground">Amounts are in the school&apos;s base currency.</p>
            {data.invoices.length === 0 ? (
              <EmptyState
                title="Nothing billed"
                description="This learner has no invoices yet."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Invoice</TableHead>
                      <TableHead className="w-32">Term</TableHead>
                      <TableHead className="w-32">Issued</TableHead>
                      <TableHead className="text-end">Total</TableHead>
                      <TableHead className="text-end">Paid</TableHead>
                      <TableHead className="text-end">Balance</TableHead>
                      <TableHead className="w-28">Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.invoices.map((row) => (
                      <TableRow key={row.invoice}>
                        <TableCell className="tabular-figures font-medium">
                          {row.number}
                        </TableCell>
                        <TableCell>{row.term}</TableCell>
                        <TableCell className="tabular-figures">
                          {row.issued_on}
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={row.total} currency="" />
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={row.paid} currency="" />
                        </TableCell>
                        <TableCell className="text-end font-medium">
                          <MoneyDisplay amount={row.balance} currency="" />
                        </TableCell>
                        <TableCell>
                          <Badge variant="outline">
                            {row.status.replace("_", " ")}
                          </Badge>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}

            <dl className="grid gap-4 sm:grid-cols-4">
              <div>
                <dt className="text-sm text-muted-foreground">Billed</dt>
                <dd className="text-lg font-medium">
                  <MoneyDisplay amount={data.total_billed} currency="" />
                </dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">Paid</dt>
                <dd className="text-lg font-medium">
                  <MoneyDisplay amount={data.total_paid} currency="" />
                </dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">Balance</dt>
                <dd className="text-lg font-medium">
                  <MoneyDisplay amount={data.balance} currency="" />
                </dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">
                  Unallocated credit
                </dt>
                <dd className="text-lg font-medium">
                  <MoneyDisplay amount={data.unallocated_credit} currency="" />
                </dd>
              </div>
            </dl>

            <p className="text-xs text-muted-foreground">
              Unallocated credit is money received and not yet applied to an
              invoice. Legacy could not represent it at all — a payment only
              existed inside one fee&apos;s JSON, so it had to belong to exactly
              one charge.
            </p>
          </CardContent>
        </Card>
      ) : null}
    </>
  );
}
