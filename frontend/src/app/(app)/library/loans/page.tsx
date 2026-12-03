"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { PermissionGate } from "@/components/shared/permission-gate";
import { IssueBookDialog } from "@/features/library/issue-book-dialog";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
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
import { ApiError } from "@/services/client";
import { libraryService } from "@/services/library";
import type { Loan } from "@/types/library";

export default function LoansPage() {
  const queryClient = useQueryClient();
  const [outstanding, setOutstanding] = useState("true");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [lostLoan, setLostLoan] = useState<Loan | null>(null);

  const filters = {
    outstanding: outstanding === "all" ? undefined : outstanding,
    search: search.trim() || undefined,
    page,
    page_size: 50,
  };

  const loans = useQuery({
    queryKey: ["library", "loans", filters],
    queryFn: () => libraryService.listLoans(filters),
  });

  const overdue = useQuery({
    queryKey: ["library", "overdue"],
    queryFn: () => libraryService.overdue(),
  });

  const returnBook = useMutation({
    mutationFn: ({ id, waive }: { id: number; waive: boolean }) =>
      libraryService.returnBook(id, { waive_fine: waive }),
    onSuccess: (loan) => {
      toast.success(
        loan.days_overdue > 0
          ? `Returned ${loan.days_overdue} days late.`
          : "Returned on time."
      );
      void queryClient.invalidateQueries({ queryKey: ["library"] });
      setPage(1);
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not record the return."
      ),
  });

  const renew = useMutation({
    mutationFn: (id: number) => libraryService.renew(id),
    onSuccess: (loan) => {
      toast.success(`Renewed until ${loan.due_on}.`);
      void queryClient.invalidateQueries({ queryKey: ["library"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not renew the loan."
      ),
  });

  const markLost = useMutation({
    mutationFn: (id: number) => libraryService.markLost(id),
    onSuccess: () => { toast.success("Book marked lost and the loan closed."); setLostLoan(null); setPage(1); void queryClient.invalidateQueries({ queryKey: ["library"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not mark the book lost."),
  });

  const rows = loans.data?.results ?? [];
  const overdueRows = overdue.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Loans"
        description="The due date is set when a book goes out and is never overwritten — so how late a return was stays answerable."
        crumbs={[{ label: "Library" }, { label: "Loans" }]}
        actions={<PermissionGate module="library.issue" action="add"><IssueBookDialog onIssued={() => { setPage(1); setOutstanding("true"); setSearch(""); }} /></PermissionGate>}
      />

      {overdueRows.length > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <AlertTriangle className="size-4 text-amber-500" aria-hidden />
              {overdueRows.length} overdue —{" "}
              <MoneyDisplay amount={overdue.data?.total_fine} /> in fines
            </CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={libraryService.overdueCsvUrl()}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Book</TableHead>
                    <TableHead>Member</TableHead>
                    <TableHead className="w-28">Due</TableHead>
                    <TableHead className="w-24 text-end">Days late</TableHead>
                    <TableHead className="text-end">Fine so far</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {overdueRows.map((row) => (
                    <TableRow key={row.loan}>
                      <TableCell>{row.book}</TableCell>
                      <TableCell>
                        {row.member}
                        <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                          {row.card_no}
                        </span>
                      </TableCell>
                      <TableCell className="tabular-figures">{row.due_on}</TableCell>
                      <TableCell className="text-end tabular-figures text-amber-600 dark:text-amber-500">
                        {row.days_overdue}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.fine} />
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
              <Label htmlFor="ln-filter">Show</Label>
              <Select value={outstanding} onValueChange={(value) => { setOutstanding(value); setPage(1); }}>
                <SelectTrigger id="ln-filter" className="w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="true">Out on loan</SelectItem>
                  <SelectItem value="false">Returned</SelectItem>
                  <SelectItem value="all">All</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2"><Label htmlFor="loan-search">Search loans</Label><Input id="loan-search" className="w-72" placeholder="Book, accession or card number" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></div>
          </div>

          {loans.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : loans.isError ? (
            <ErrorState
              message="Could not load loans."
              onRetry={() => loans.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing to show"
              description="No loans match this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Book</TableHead>
                    <TableHead>Member</TableHead>
                    <TableHead className="w-28">Issued</TableHead>
                    <TableHead className="w-28">Due</TableHead>
                    <TableHead className="w-28">Returned</TableHead>
                    <TableHead className="text-end">Fine</TableHead>
                    <TableHead className="w-44" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((loan) => (
                    <TableRow key={loan.id}>
                      <TableCell>
                        {loan.book_title}
                        <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                          {loan.accession_no}
                        </span>
                      </TableCell>
                      <TableCell>{loan.member_name}</TableCell>
                      <TableCell className="tabular-figures">
                        {loan.issued_on}
                      </TableCell>
                      <TableCell className="tabular-figures">{loan.due_on}</TableCell>
                      <TableCell className="tabular-figures">
                        {loan.returned_on ?? (
                          <Badge variant={loan.is_overdue ? "destructive" : "outline"}>
                            {loan.is_overdue
                              ? `${loan.days_overdue}d late`
                              : "Out"}
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell className="text-end">
                        {loan.fine_waived ? (
                          <span className="text-xs text-muted-foreground">Waived</span>
                        ) : (
                          <MoneyDisplay amount={loan.fine} />
                        )}
                      </TableCell>
                      <TableCell className="space-x-1 text-end">
                        {loan.returned_on === null ? (
                          <>
                            <PermissionGate module="library.issue" action="change">
                              <Button
                                size="sm"
                                disabled={returnBook.isPending}
                                onClick={() =>
                                  returnBook.mutate({ id: loan.id, waive: false })
                                }
                              >
                                Return
                              </Button>
                              {!loan.is_overdue ? (
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  disabled={renew.isPending}
                                  onClick={() => renew.mutate(loan.id)}
                                >
                                  Renew
                                </Button>
                              ) : null}
                            </PermissionGate>
                            {loan.is_overdue ? (
                              <PermissionGate module="library.issue" action="approve">
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  disabled={returnBook.isPending}
                                  onClick={() =>
                                    returnBook.mutate({ id: loan.id, waive: true })
                                  }
                                >
                                  Return, waive
                                </Button>
                              </PermissionGate>
                            ) : null}
                            <PermissionGate module="library.issue" action="approve"><Button size="sm" variant="ghost" onClick={() => setLostLoan(loan)}>Mark lost</Button></PermissionGate>
                          </>
                        ) : loan.is_lost ? (
                          <Badge variant="secondary">Lost</Badge>
                        ) : null}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
          {loans.data && <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground"><span>{loans.data.count} loans</span><div className="flex items-center gap-2"><Button variant="outline" size="sm" disabled={page <= 1 || loans.isFetching} onClick={() => setPage((value) => value - 1)}>Previous</Button><span>Page {loans.data.page} of {loans.data.total_pages}</span><Button variant="outline" size="sm" disabled={page >= loans.data.total_pages || loans.isFetching} onClick={() => setPage((value) => value + 1)}>Next</Button></div></div>}
        </CardContent>
      </Card>
      <Dialog open={lostLoan !== null} onOpenChange={(open) => { if (!open && !markLost.isPending) setLostLoan(null); }}><DialogContent><DialogHeader><DialogTitle>Mark this copy lost?</DialogTitle><DialogDescription>This closes the loan for {lostLoan?.member_name}, reduces the copies held by one, and records the book&apos;s replacement cost as a fine.</DialogDescription></DialogHeader><DialogFooter><Button variant="outline" onClick={() => setLostLoan(null)} disabled={markLost.isPending}>Cancel</Button><Button variant="destructive" onClick={() => { if (lostLoan) markLost.mutate(lostLoan.id); }} disabled={markLost.isPending}>{markLost.isPending ? "Saving…" : "Mark lost"}</Button></DialogFooter></DialogContent></Dialog>
    </>
  );
}
