"use client";

import { useQuery } from "@tanstack/react-query";
import { Printer } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PrintReceipt } from "@/features/billing/print-receipt";
import { ManageAllocations } from "@/features/billing/manage-allocations";
import { billingService } from "@/services/billing";
import type { Receipt } from "@/types/billing";

export default function ReceiptsPage() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [printingId, setPrintingId] = useState<number | null>(null);
  const payments = useQuery({
    queryKey: ["billing", "receipts", search, page],
    queryFn: () => billingService.listPayments({ search: search || undefined, page, ordering: "-received_on" }),
  });
  const reviewQueue = useQuery({
    queryKey: ["billing", "paynow-review-count"],
    queryFn: () => billingService.listPaynowReview({ page_size: 1 }),
  });
  useEffect(() => {
    const clear = () => setReceipt(null);
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, []);

  async function print(id: number) {
    setPrintingId(id);
    try {
      const result = await billingService.receipt(id);
      flushSync(() => setReceipt(result));
      window.print();
    } catch {
      toast.error("Could not load that receipt for printing.");
    } finally {
      setPrintingId(null);
    }
  }

  return <>
    <PageHeader title="Receipts" description="Find and print recorded payments." crumbs={[{ label: "Billing" }, { label: "Receipts" }]} />
    {reviewQueue.data && reviewQueue.data.count > 0 && <div className="mb-4 rounded-md border border-amber-500/40 bg-amber-500/10 p-4 text-sm"><strong>{reviewQueue.data.count}</strong> online {reviewQueue.data.count === 1 ? "payment needs" : "payments need"} financial review. <Link className="font-medium text-primary underline" href="/billing/paynow-review">Open review queue</Link></div>}
    <Card><CardContent className="space-y-4 pt-6">
      <Input aria-label="Search receipts" placeholder="Receipt number, learner or admission number" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} className="max-w-md" />
      <p className="text-sm text-muted-foreground">Amounts are in the school&apos;s base currency.</p>
      {payments.isLoading ? <TableSkeleton rows={5} columns={5} /> : payments.isError ? <ErrorState message="Could not load receipts." onRetry={() => payments.refetch()} /> : !payments.data?.results.length ? <EmptyState title="No receipts found" description="Try a different search or record a payment." /> : <>
        <div className="overflow-x-auto rounded-md border"><Table><TableHeader><TableRow><TableHead>Receipt</TableHead><TableHead>Learner</TableHead><TableHead>Date</TableHead><TableHead>Method</TableHead><TableHead className="text-right">Amount</TableHead><TableHead><span className="sr-only">Actions</span></TableHead></TableRow></TableHeader><TableBody>
          {payments.data.results.map((payment) => <TableRow key={payment.id}><TableCell>{payment.number}</TableCell><TableCell>{payment.learner_name}<span className="ml-2 text-muted-foreground">{payment.admission_no}</span></TableCell><TableCell>{payment.received_on}</TableCell><TableCell>{payment.method_display}</TableCell><TableCell className="text-right"><MoneyDisplay amount={payment.amount} currency="" /></TableCell><TableCell><div className="flex flex-wrap gap-2"><ManageAllocations payment={payment} /><Button variant="outline" size="sm" disabled={printingId !== null} onClick={() => print(payment.id)}><Printer className="size-4" aria-hidden /> {printingId === payment.id ? "Loading…" : "Print"}</Button></div></TableCell></TableRow>)}
        </TableBody></Table></div>
        <div className="flex items-center justify-between text-sm"><span>Page {page} of {payments.data.total_pages} · {payments.data.count} receipts</span><div className="flex gap-2"><Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>Previous</Button><Button variant="outline" size="sm" disabled={page >= payments.data.total_pages} onClick={() => setPage((current) => current + 1)}>Next</Button></div></div>
      </>}
    </CardContent></Card>
    {receipt ? <PrintReceipt receipt={receipt} /> : null}
  </>;
}
