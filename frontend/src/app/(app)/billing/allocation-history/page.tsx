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

export default function AllocationHistoryPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const history = useQuery({ queryKey: ["billing", "allocation-history", page, search],
    queryFn: () => billingService.listAllocationHistory({ page, search: search.trim() || undefined }) });

  return <>
    <PageHeader title="Allocation History" description="Review recorded receipt allocation changes." crumbs={[{ label: "Billing" }, { label: "Allocation History" }]} actions={<Button variant="outline" className="print:hidden" disabled={!history.isSuccess} onClick={() => window.print()}>Print this page</Button>} />
    <Card><CardContent className="space-y-4 pt-6">
      <p className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-sm">This history records changes made through the billing service after the feature is deployed. Earlier changes cannot be reconstructed, and direct database writes are not included. A reversal returns the allocation to receipt credit; it is not a refund.</p>
      <Input aria-label="Search allocation history" placeholder="Receipt, invoice, learner or admission number" className="max-w-lg" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
      {history.isLoading ? <TableSkeleton rows={4} columns={6} /> : history.isError ? <ErrorState message="Could not load allocation history." onRetry={() => { void history.refetch(); }} /> : !history.data?.results.length ? <EmptyState title="No matching events" description="No recorded events match the search. Earlier changes may not have been recorded." /> : <>
        <div className="overflow-x-auto rounded-md border"><Table><TableHeader><TableRow><TableHead>When and action</TableHead><TableHead>Receipt and invoice</TableHead><TableHead>Learner</TableHead><TableHead>Before</TableHead><TableHead>After</TableHead><TableHead>Reason and actor</TableHead></TableRow></TableHeader><TableBody>
          {history.data.results.map((row) => <TableRow key={row.id}><TableCell><span className="capitalize">{row.action}</span><span className="block text-xs text-muted-foreground">{new Date(row.occurred_at).toLocaleString()}</span></TableCell><TableCell>{row.receipt}<span className="block text-xs text-muted-foreground">Invoice {row.invoice}</span></TableCell><TableCell>{row.learner}<span className="block text-xs text-muted-foreground">{row.admission_no}</span></TableCell><TableCell>{row.amount_before === null ? "—" : <MoneyDisplay amount={row.amount_before} />}</TableCell><TableCell>{row.amount_after === null ? "—" : <MoneyDisplay amount={row.amount_after} />}</TableCell><TableCell>{row.reason || "No reason recorded"}<span className="block text-xs text-muted-foreground">{row.actor || "System or unavailable user"}</span></TableCell></TableRow>)}
        </TableBody></Table></div>
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground"><span>{history.data.count} events · Page {history.data.page} of {history.data.total_pages}</span><div className="flex gap-2"><Button variant="outline" size="sm" disabled={page <= 1 || history.isFetching} onClick={() => setPage((value) => value - 1)}>Previous</Button><Button variant="outline" size="sm" disabled={page >= history.data.total_pages || history.isFetching} onClick={() => setPage((value) => value + 1)}>Next</Button></div></div>
      </>}
    </CardContent></Card>
  </>;
}
