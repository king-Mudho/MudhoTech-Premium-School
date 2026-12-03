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

export default function PaynowReviewPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const reviews = useQuery({ queryKey: ["billing", "paynow-review", page, search], queryFn: () => billingService.listPaynowReview({ page, search: search.trim() || undefined }) });

  return <>
    <PageHeader title="Online Payment Review" description="Online payments and uncertain attempts requiring financial reconciliation." crumbs={[{ label: "Billing" }, { label: "Online Payment Review" }]} />
    <Card><CardContent className="space-y-4 pt-6">
      <p className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-sm">Review each item against Paynow and the school accounts. An unknown outcome does not mean payment failed: investigate the original attempt before requesting another payment. Confirmed payments may need a receipt. Disputes, refunds and conflicting updates do not automatically reverse an existing receipt.</p>
      <Input aria-label="Search payment review" placeholder="Learner, admission number, receipt or reference" className="max-w-lg" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} />
      {reviews.isLoading ? <TableSkeleton rows={4} columns={6} /> : reviews.isError ? <ErrorState message="Could not load the review queue." onRetry={() => { void reviews.refetch(); }} /> : !reviews.data?.results.length ? <EmptyState title="No matching payments" description="Try another search, or check again when a payment needs a receipt or review." /> : <>
        <div className="overflow-x-auto rounded-md border"><Table><TableHeader><TableRow><TableHead>Learner</TableHead><TableHead>Provider update</TableHead><TableHead>Amount</TableHead><TableHead>Receipt</TableHead><TableHead>Payment status</TableHead><TableHead>Attempt reference</TableHead></TableRow></TableHeader><TableBody>
          {reviews.data.results.map((row) => <TableRow key={row.reference}><TableCell>{row.learner}<span className="block text-xs text-muted-foreground">{row.admission_no}</span></TableCell><TableCell><span className="capitalize">{row.last_review_status || (row.requires_review ? "Review required" : row.review_reason === "provider_outcome_unknown" ? "Provider outcome unknown" : row.review_reason === "not_started" ? "Not started; review needed" : "Receipt pending")}</span>{(row.review_reason === "provider_outcome_unknown" || row.review_reason === "not_started") && <span className="block text-xs text-muted-foreground">Investigate the original attempt before retrying.</span>}{row.last_review_at && <span className="block text-xs text-muted-foreground">{new Date(row.last_review_at).toLocaleString()}</span>}{row.last_provider_reference && <span className="block text-xs text-muted-foreground">Paynow reference: {row.last_provider_reference}</span>}</TableCell><TableCell><MoneyDisplay amount={row.amount} currency={row.currency ? `${row.currency} ` : ""} />{!row.currency && <span className="block text-xs text-muted-foreground">Currency not recorded</span>}</TableCell><TableCell>{row.receipt || "No receipt"}</TableCell><TableCell className="capitalize">{row.status}</TableCell><TableCell className="font-mono text-xs">{row.reference}</TableCell></TableRow>)}
        </TableBody></Table></div>
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground"><span>{reviews.data.count} payments · Page {reviews.data.page} of {reviews.data.total_pages}</span><div className="flex gap-2"><Button variant="outline" size="sm" disabled={page <= 1 || reviews.isFetching} onClick={() => setPage((value) => value - 1)}>Previous</Button><Button variant="outline" size="sm" disabled={page >= reviews.data.total_pages || reviews.isFetching} onClick={() => setPage((value) => value + 1)}>Next</Button></div></div>
      </>}
    </CardContent></Card>
  </>;
}
