"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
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
import { InvoiceActions } from "@/features/billing/invoice-actions";
import { RaiseInvoicesDialog } from "@/features/billing/raise-invoices-dialog";
import { ReceivePaymentDialog } from "@/features/billing/receive-payment-dialog";
import { useAuth } from "@/providers/auth-provider";
import { billingService } from "@/services/billing";
import { settingsService } from "@/services/settings";
import type { InvoiceStatus } from "@/types/billing";

const STATUS_VARIANT: Record<
  InvoiceStatus,
  "secondary" | "outline" | "success" | "warning"
> = {
  draft: "outline",
  issued: "warning",
  part_paid: "secondary",
  paid: "success",
  cancelled: "outline",
};

export default function InvoicesPage() {
  const { can } = useAuth();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const termId = context.data?.academic_term?.id;

  const invoices = useQuery({
    queryKey: ["billing", "invoices", search, status, page, termId],
    queryFn: () =>
      billingService.listInvoices({
        search: search || undefined,
        status: status === "all" ? undefined : status,
        term: termId,
        page,
      }),
    placeholderData: keepPreviousData,
  });

  const totalPages = invoices.data?.total_pages ?? 1;

  return (
    <>
      <PageHeader
        title="Invoices"
        description="What each learner owes this term. Invoices are term-scoped."
        crumbs={[{ label: "Billing" }, { label: "Invoices" }]}
        actions={
          <div className="flex flex-wrap gap-2">
            {can("billing.invoice", "add") ? <RaiseInvoicesDialog /> : null}
            {can("billing.payment", "add") ? <ReceivePaymentDialog /> : null}
          </div>
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative">
              <Search
                className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                aria-hidden
              />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Invoice no., learner or admission no."
                aria-label="Search invoices"
                className="w-80 ps-8"
              />
            </div>

            <Select
              value={status}
              onValueChange={(v) => {
                setStatus(v);
                setPage(1);
              }}
            >
              <SelectTrigger className="w-44" aria-label="Status">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All statuses</SelectItem>
                <SelectItem value="issued">Issued</SelectItem>
                <SelectItem value="part_paid">Partly paid</SelectItem>
                <SelectItem value="paid">Paid</SelectItem>
                <SelectItem value="cancelled">Cancelled</SelectItem>
              </SelectContent>
            </Select>
          </div>

          {invoices.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : invoices.isError ? (
            <ErrorState
              message="Could not load invoices."
              onRetry={() => invoices.refetch()}
            />
          ) : (invoices.data?.results.length ?? 0) === 0 ? (
            <EmptyState
              title="No invoices"
              description="Raise invoices for a class from a fee structure to get started."
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Invoice</TableHead>
                      <TableHead>Learner</TableHead>
                      <TableHead className="w-32">Term</TableHead>
                      <TableHead className="text-end">Total</TableHead>
                      <TableHead className="text-end">Paid</TableHead>
                      <TableHead className="text-end">Balance</TableHead>
                      <TableHead className="w-28">Status</TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {invoices.data?.results.map((invoice) => (
                      <TableRow key={invoice.id}>
                        <TableCell className="tabular-figures font-medium">
                          {invoice.number}
                        </TableCell>
                        <TableCell>
                          {invoice.learner_name}
                          <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                            {invoice.admission_no}
                          </span>
                        </TableCell>
                        <TableCell>{invoice.term_name}</TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={invoice.total} />
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={invoice.amount_paid} />
                        </TableCell>
                        <TableCell className="text-end font-medium">
                          <MoneyDisplay amount={invoice.balance} />
                        </TableCell>
                        <TableCell>
                          <Badge variant={STATUS_VARIANT[invoice.status]}>
                            {invoice.status.replace("_", " ")}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-end">
                          <InvoiceActions invoice={invoice} />
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {invoices.data?.count} invoice
                  {invoices.data?.count === 1 ? "" : "s"}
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
