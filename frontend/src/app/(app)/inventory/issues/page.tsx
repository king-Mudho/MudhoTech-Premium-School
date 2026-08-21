"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { inventoryService } from "@/services/inventory";

export default function ItemIssuesPage() {
  const queryClient = useQueryClient();
  const [outstanding, setOutstanding] = useState("true");

  const filters = {
    outstanding: outstanding === "all" ? undefined : outstanding,
    page_size: 50,
  };

  const issues = useQuery({
    queryKey: ["inventory", "issues", filters],
    queryFn: () => inventoryService.listIssues(filters),
  });

  const returnItem = useMutation({
    mutationFn: (id: number) => inventoryService.returnItem(id),
    onSuccess: (issue) => {
      toast.success(
        issue.is_outstanding
          ? `${issue.quantity_outstanding} still out.`
          : `${issue.item_name} fully returned.`
      );
      void queryClient.invalidateQueries({ queryKey: ["inventory"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not record the return."
      ),
  });

  const rows = issues.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Item Issues"
        description="What is out is counted from what has come back — there is no flag to get the wrong way round."
        crumbs={[{ label: "Inventory" }, { label: "Issues" }]}
        actions={
          <Button variant="outline" asChild>
            <a href={inventoryService.outstandingCsvUrl()}>
              <Download className="size-4" aria-hidden /> Export outstanding
            </a>
          </Button>
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="ii-filter">Show</Label>
              <Select value={outstanding} onValueChange={setOutstanding}>
                <SelectTrigger id="ii-filter" className="w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="true">Still out</SelectItem>
                  <SelectItem value="false">Fully returned</SelectItem>
                  <SelectItem value="all">All</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {issues.isLoading ? (
            <TableSkeleton rows={8} columns={7} />
          ) : issues.isError ? (
            <ErrorState
              message="Could not load item issues."
              onRetry={() => issues.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing to show"
              description="No issues match this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Item</TableHead>
                    <TableHead>Issued to</TableHead>
                    <TableHead className="w-28">Issued</TableHead>
                    <TableHead className="w-28">Due</TableHead>
                    <TableHead className="w-24 text-end">Qty</TableHead>
                    <TableHead className="w-28 text-end">Still out</TableHead>
                    <TableHead className="w-32" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((issue) => (
                    <TableRow key={issue.id}>
                      <TableCell>
                        {issue.item_name}
                        <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                          {issue.item_code}
                        </span>
                      </TableCell>
                      <TableCell>{issue.issued_to_name}</TableCell>
                      <TableCell className="tabular-figures">
                        {issue.issued_on}
                      </TableCell>
                      <TableCell className="tabular-figures">
                        {issue.due_on ?? (
                          <span className="text-xs text-muted-foreground">
                            Consumable
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {issue.quantity}
                      </TableCell>
                      <TableCell className="text-end">
                        {issue.is_outstanding ? (
                          <Badge
                            variant={
                              issue.days_overdue > 0 ? "destructive" : "secondary"
                            }
                            className="tabular-figures"
                          >
                            {issue.quantity_outstanding}
                            {issue.days_overdue > 0
                              ? ` · ${issue.days_overdue}d late`
                              : ""}
                          </Badge>
                        ) : (
                          <span className="text-xs text-muted-foreground">
                            Returned
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-end">
                        {issue.is_outstanding ? (
                          <PermissionGate module="inventory.issue" action="change">
                            <Button
                              size="sm"
                              disabled={returnItem.isPending}
                              onClick={() => returnItem.mutate(issue.id)}
                            >
                              Return all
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
