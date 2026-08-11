"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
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
import { ApiError } from "@/services/client";
import { partnersService } from "@/services/partners";
import {
  PARTNER_INVOICE_STATUS_LABEL,
  type PartnerInvoiceStatus,
} from "@/types/partners";

const STATUS_VARIANT: Record<
  PartnerInvoiceStatus,
  "default" | "secondary" | "outline"
> = {
  draft: "outline",
  issued: "secondary",
  part_paid: "secondary",
  paid: "default",
  cancelled: "outline",
};

const BUCKET_LABEL: Record<string, string> = {
  current: "Not yet due",
  "1-30": "1–30 days",
  "31-60": "31–60 days",
  "61-90": "61–90 days",
  "90+": "Over 90 days",
};

export default function PartnerInvoicesPage() {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState("all");
  const [search, setSearch] = useState("");

  const filters = {
    kind: kind === "all" ? undefined : kind,
    search: search || undefined,
    page_size: 50,
  };

  const invoices = useQuery({
    queryKey: ["partners", "invoices", filters],
    queryFn: () => partnersService.listInvoices(filters),
  });

  const outstandingFilters = { kind: kind === "all" ? undefined : kind };
  const outstanding = useQuery({
    queryKey: ["partners", "outstanding", outstandingFilters],
    queryFn: () => partnersService.outstanding(outstandingFilters),
  });

  const issue = useMutation({
    mutationFn: (id: number) => partnersService.issueInvoice(id),
    onSuccess: (invoice) => {
      toast.success(`${invoice.number} issued.`);
      void queryClient.invalidateQueries({ queryKey: ["partners"] });
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not issue the invoice."
      ),
  });

  const cancel = useMutation({
    mutationFn: (id: number) => partnersService.cancelInvoice(id),
    onSuccess: (invoice) => {
      toast.success(`${invoice.number} cancelled and its posting reversed.`);
      void queryClient.invalidateQueries({ queryKey: ["partners"] });
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not cancel the invoice."
      ),
  });

  const rows = invoices.data?.results ?? [];
  const aged = outstanding.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Trade Invoices"
        description="Sales to customers and purchases from suppliers, with one arithmetic for both."
        crumbs={[{ label: "Partners" }, { label: "Invoices" }]}
      />

      {aged.length > 0 ? (
        <Card className="mb-6">
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="text-base">
              Outstanding — <MoneyDisplay amount={outstanding.data?.total} />
            </CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={partnersService.outstandingCsvUrl(outstandingFilters)}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Invoice</TableHead>
                    <TableHead>Partner</TableHead>
                    <TableHead className="w-32">Due</TableHead>
                    <TableHead className="w-36">Age</TableHead>
                    <TableHead className="text-end">Balance</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {aged.map((row) => (
                    <TableRow key={row.invoice}>
                      <TableCell className="tabular-figures font-medium">
                        {row.number}
                      </TableCell>
                      <TableCell>{row.partner}</TableCell>
                      <TableCell className="tabular-figures">
                        {row.due_date ?? "—"}
                      </TableCell>
                      <TableCell
                        className={
                          row.bucket === "current"
                            ? "text-muted-foreground"
                            : "text-amber-600 dark:text-amber-500"
                        }
                      >
                        {BUCKET_LABEL[row.bucket] ?? row.bucket}
                      </TableCell>
                      <TableCell className="text-end font-medium">
                        <MoneyDisplay amount={row.balance} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="pi-search">Search</Label>
              <Input
                id="pi-search"
                className="w-64"
                placeholder="Number, partner or reference"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="pi-kind">Direction</Label>
              <Select value={kind} onValueChange={setKind}>
                <SelectTrigger id="pi-kind" className="w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="sales">Sales — customers</SelectItem>
                  <SelectItem value="purchase">Purchases — suppliers</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {invoices.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : invoices.isError ? (
            <ErrorState
              message="Could not load invoices."
              onRetry={() => invoices.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No invoices"
              description="Raise the first trade invoice."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Number</TableHead>
                    <TableHead>Partner</TableHead>
                    <TableHead className="w-28">Date</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="text-end">Total</TableHead>
                    <TableHead className="text-end">Balance</TableHead>
                    <TableHead className="w-32" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((invoice) => (
                    <TableRow key={invoice.id}>
                      <TableCell className="tabular-figures font-medium">
                        {invoice.number}
                        {invoice.partner_reference ? (
                          <span className="ms-2 text-xs text-muted-foreground">
                            {invoice.partner_reference}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell>{invoice.partner_name}</TableCell>
                      <TableCell className="tabular-figures">
                        {invoice.invoice_date}
                      </TableCell>
                      <TableCell>
                        <Badge variant={STATUS_VARIANT[invoice.status]}>
                          {PARTNER_INVOICE_STATUS_LABEL[invoice.status]}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={invoice.total} />
                      </TableCell>
                      <TableCell className="text-end font-medium">
                        <MoneyDisplay amount={invoice.balance} />
                      </TableCell>
                      <TableCell className="text-end">
                        {invoice.status === "draft" ? (
                          <PermissionGate module="partners.invoice" action="change">
                            <Button
                              size="sm"
                              variant="ghost"
                              disabled={issue.isPending}
                              onClick={() => issue.mutate(invoice.id)}
                            >
                              Issue
                            </Button>
                          </PermissionGate>
                        ) : invoice.status !== "cancelled" &&
                          invoice.amount_paid === "0.0000" ? (
                          <PermissionGate module="partners.invoice" action="approve">
                            <Button
                              size="sm"
                              variant="ghost"
                              disabled={cancel.isPending}
                              onClick={() => cancel.mutate(invoice.id)}
                            >
                              Cancel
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
    </>
  );
}
