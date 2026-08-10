"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Undo2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { PermissionGate } from "@/components/shared/permission-gate";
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
import { JournalEntryDialog } from "@/features/finance/journal-entry-dialog";
import { ApiError } from "@/services/client";
import { financeService } from "@/services/finance";
import { ENTRY_SOURCE_LABEL, type EntryStatus } from "@/types/finance";

const STATUS_VARIANT: Record<EntryStatus, "default" | "secondary" | "outline"> = {
  posted: "default",
  draft: "outline",
  reversed: "secondary",
};

export default function JournalPage() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");

  const filters = {
    search: search || undefined,
    status: status === "all" ? undefined : status,
    page_size: 50,
  };

  const entries = useQuery({
    queryKey: ["finance", "entries", filters],
    queryFn: () => financeService.listEntries(filters),
  });

  const reverse = useMutation({
    mutationFn: (id: number) => financeService.reverseEntry(id),
    onSuccess: (reversal) => {
      toast.success(`Reversed by ${reversal.number}.`);
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not reverse the entry."
      ),
  });

  const post = useMutation({
    mutationFn: (id: number) => financeService.postEntry(id),
    onSuccess: (entry) => {
      toast.success(`${entry.number} posted.`);
      void queryClient.invalidateQueries({ queryKey: ["finance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not post the entry."
      ),
  });

  const rows = entries.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Journal"
        description="Balanced double-entry transactions. A posted entry is corrected by reversal, never edited."
        crumbs={[{ label: "Finance" }, { label: "Journal" }]}
        actions={
          <PermissionGate module="finance.journal" action="add">
            <JournalEntryDialog />
          </PermissionGate>
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="je-search">Search</Label>
              <Input
                id="je-search"
                className="w-64"
                placeholder="Number, narration or reference"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="je-status">Status</Label>
              <Select value={status} onValueChange={setStatus}>
                <SelectTrigger id="je-status" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="posted">Posted</SelectItem>
                  <SelectItem value="draft">Draft</SelectItem>
                  <SelectItem value="reversed">Reversed</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {entries.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : entries.isError ? (
            <ErrorState
              message="Could not load journal entries."
              onRetry={() => entries.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No journal entries"
              description="Post the first entry, or switch on automatic posting from Billing under Finance settings."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Number</TableHead>
                    <TableHead className="w-28">Date</TableHead>
                    <TableHead>Narration</TableHead>
                    <TableHead className="w-40">Source</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="text-end">Amount</TableHead>
                    <TableHead className="w-28" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((entry) => (
                    <TableRow key={entry.id}>
                      <TableCell className="tabular-figures font-medium">
                        {entry.number}
                      </TableCell>
                      <TableCell className="tabular-figures">{entry.entry_date}</TableCell>
                      <TableCell>
                        {entry.narration}
                        {entry.reversed_by_number ? (
                          <span className="ms-2 text-xs text-muted-foreground">
                            reversed by {entry.reversed_by_number}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {ENTRY_SOURCE_LABEL[entry.source] ?? entry.source}
                      </TableCell>
                      <TableCell>
                        <Badge variant={STATUS_VARIANT[entry.status]}>
                          {entry.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={entry.total_debit} />
                      </TableCell>
                      <TableCell className="text-end">
                        {entry.status === "draft" ? (
                          <PermissionGate module="finance.journal" action="change">
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={post.isPending}
                              onClick={() => post.mutate(entry.id)}
                            >
                              Post
                            </Button>
                          </PermissionGate>
                        ) : entry.status === "posted" ? (
                          <PermissionGate module="finance.journal" action="approve">
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={reverse.isPending}
                              onClick={() => reverse.mutate(entry.id)}
                            >
                              <Undo2 className="size-4" aria-hidden /> Reverse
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
