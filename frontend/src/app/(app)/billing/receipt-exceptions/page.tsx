"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";

const reasons: Record<string, string> = {
  deleted_with_allocations: "Deleted receipt has allocations",
  deleted_with_online_link: "Deleted receipt has an online payment link",
  deleted_with_matching_journal_reference: "Deleted receipt has a matching journal reference",
  receipt_overallocated: "Allocations exceed the receipt amount",
  allocation_learner_mismatch: "Allocation belongs to a different learner",
  allocation_to_cancelled_or_deleted_invoice: "Allocation points to a cancelled or deleted invoice",
};

export default function ReceiptExceptionsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const review = useQuery({ queryKey: ["billing", "receipt-exceptions", page, search],
    queryFn: () => billingService.listReceiptExceptions({ page, search: search.trim() || undefined }) });

  return <>
    <PageHeader title="Receipt Exceptions" description="Review possible receipt and allocation inconsistencies." crumbs={[{ label: "Billing" }, { label: "Receipt Exceptions" }]} actions={<Button variant="outline" className="print:hidden" disabled={!review.isSuccess} onClick={() => window.print()}>Print this page</Button>} />
    <Card><CardContent className="space-y-4 pt-6">
      <p className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-sm">This read-only review flags records for an accountant to investigate. A matching journal reference is a lead, not proof of a posting. Check the original records and approved accounting process before making any correction.</p>
      <Input aria-label="Search receipt exceptions" placeholder="Receipt, learner or admission number" className="max-w-lg" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
      {review.isLoading ? <TableSkeleton rows={4} columns={5} /> : review.isError ? <ErrorState message={review.error instanceof ApiError && review.error.isForbidden ? "Billing report and journal viewing permissions are required." : "Could not load receipt exceptions."} onRetry={() => { void review.refetch(); }} /> : !review.data?.results.length ? <EmptyState title="No matching exceptions" description="No records match these checks and search. This does not establish that all accounts are reconciled." /> : <>
        <div className="overflow-x-auto rounded-md border"><Table><TableHeader><TableRow><TableHead>Receipt</TableHead><TableHead>Learner</TableHead><TableHead>Amount</TableHead><TableHead>Allocated</TableHead><TableHead>Review reasons</TableHead></TableRow></TableHeader><TableBody>
          {review.data.results.map((row) => <TableRow key={row.id}><TableCell>{row.number}<span className="block text-xs text-muted-foreground">{row.received_on}{row.deleted_at ? " · Deleted" : ""}</span></TableCell><TableCell>{row.learner}<span className="block text-xs text-muted-foreground">{row.admission_no}</span></TableCell><TableCell><MoneyDisplay amount={row.amount} /></TableCell><TableCell><MoneyDisplay amount={row.allocated_total} /></TableCell><TableCell><ul className="list-disc pl-4">{row.reasons.map((reason) => <li key={reason}>{reasons[reason] ?? reason}</li>)}</ul></TableCell></TableRow>)}
        </TableBody></Table></div>
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground"><span>{review.data.count} receipts · Page {review.data.page} of {review.data.total_pages}</span><div className="flex gap-2"><Button variant="outline" size="sm" disabled={page <= 1 || review.isFetching} onClick={() => setPage((value) => value - 1)}>Previous</Button><Button variant="outline" size="sm" disabled={page >= review.data.total_pages || review.isFetching} onClick={() => setPage((value) => value + 1)}>Next</Button></div></div>
      </>}
    </CardContent></Card>
  </>;
}
