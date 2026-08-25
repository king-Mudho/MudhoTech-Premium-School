"use client";

/**
 * The front desk — everything open, plus who is in the building.
 *
 * ★ Legacy kept enquiries and complaints in two tables with no status between
 * them, so a handover meant reading both screens and guessing. And the visitor
 * book stored arrival and departure as `varchar(20)`, so "who is on site?" —
 * the one question it exists to answer — could not be asked.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download, LogOut } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/services/client";
import { helpdeskService } from "@/services/helpdesk";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function FrontDeskPage() {
  const queryClient = useQueryClient();
  const [overdueOnly, setOverdueOnly] = useState(false);

  const filters = { overdue: overdueOnly ? "true" : undefined };

  const tickets = useQuery({
    queryKey: ["helpdesk", "open-tickets", filters],
    queryFn: () => helpdeskService.openTickets(filters),
  });

  const onSite = useQuery({
    queryKey: ["helpdesk", "on-site"],
    queryFn: () => helpdeskService.onSite(),
  });

  const signOut = useMutation({
    mutationFn: (id: number) => helpdeskService.signOut(id),
    onSuccess: (visit) => {
      toast.success(`${visit.name} signed out after ${visit.minutes_on_site} min.`);
      void queryClient.invalidateQueries({ queryKey: ["helpdesk"] });
    },
    onError: (error) => toast.error(message(error, "Could not sign them out.")),
  });

  const ticketRows = tickets.data?.rows ?? [];
  const onSiteRows = onSite.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Front Desk"
        description="Everything still open, and everyone currently in the building."
        crumbs={[{ label: "Help Desk" }, { label: "Front Desk" }]}
      />

      {(tickets.data?.overdue ?? 0) > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <AlertTriangle className="size-4 text-amber-500" aria-hidden />
            <span>
              <span className="font-medium">{tickets.data?.overdue}</span>{" "}
              {tickets.data?.overdue === 1 ? "item is" : "items are"} past their
              due date.
            </span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setOverdueOnly(true)}
            >
              Show only those
            </Button>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">Open items</CardTitle>
            <div className="flex items-center gap-3">
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={overdueOnly}
                  onCheckedChange={(checked) => setOverdueOnly(checked === true)}
                />
                Overdue only
              </label>
              <Button variant="outline" size="sm" asChild>
                <a href={helpdeskService.openTicketsCsvUrl(filters)}>
                  <Download className="size-4" aria-hidden /> Export
                </a>
              </Button>
            </div>
          </CardHeader>
          <CardContent>
            {tickets.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : tickets.isError ? (
              <ErrorState
                message="Could not load open items."
                onRetry={() => tickets.refetch()}
              />
            ) : ticketRows.length === 0 ? (
              <EmptyState
                title="Nothing open"
                description={
                  overdueOnly
                    ? "Nothing is past its due date."
                    : "Every enquiry and complaint has been dealt with."
                }
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-28">Reference</TableHead>
                      <TableHead className="w-24">Kind</TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead className="w-40">Subject</TableHead>
                      <TableHead className="w-36">Assigned to</TableHead>
                      <TableHead className="w-28">Due</TableHead>
                      <TableHead className="w-24 text-end">Open</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {ticketRows.map((row) => (
                      <TableRow key={`${row.kind}-${row.id}`}>
                        <TableCell className="tabular-figures font-medium">
                          {row.reference}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.kind === "enquiry" ? "Enquiry" : "Complaint"}
                        </TableCell>
                        <TableCell>{row.name}</TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.subject}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.assigned_to || "—"}
                        </TableCell>
                        <TableCell>
                          {row.is_overdue ? (
                            <Badge variant="destructive" className="tabular-figures">
                              {row.due_on}
                            </Badge>
                          ) : (
                            <span className="tabular-figures text-muted-foreground">
                              {row.due_on ?? "—"}
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="text-end tabular-figures text-muted-foreground">
                          {row.days_open}d
                        </TableCell>
                      </TableRow>
                    ))}
                    <TableRow className="border-t-2 font-medium">
                      <TableCell colSpan={7}>
                        {tickets.data?.total} open,{" "}
                        {tickets.data?.overdue} overdue
                      </TableCell>
                    </TableRow>
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">On site now</CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={helpdeskService.onSiteCsvUrl()}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            {onSite.isLoading ? (
              <TableSkeleton rows={4} columns={3} />
            ) : onSite.isError ? (
              <ErrorState
                message="Could not load the visitor list."
                onRetry={() => onSite.refetch()}
              />
            ) : onSiteRows.length === 0 ? (
              <EmptyState
                title="Nobody on site"
                description="Everyone signed in has signed out again."
              />
            ) : (
              <>
                <p className="mb-3 text-sm text-muted-foreground">
                  <span className="font-medium text-foreground">
                    {onSite.data?.total_people}
                  </span>{" "}
                  {onSite.data?.total_people === 1 ? "person" : "people"} across{" "}
                  {onSite.data?.total_visits}{" "}
                  {onSite.data?.total_visits === 1 ? "visit" : "visits"}.
                </p>
                <ul className="space-y-3">
                  {onSiteRows.map((row) => (
                    <li
                      key={row.visit}
                      className="flex items-start justify-between gap-3 border-b pb-3 last:border-0 last:pb-0"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium">{row.name}</p>
                        <p className="text-xs text-muted-foreground">
                          {row.purpose}
                          {row.visiting ? ` · ${row.visiting}` : ""}
                        </p>
                        <p className="text-xs text-muted-foreground tabular-figures">
                          {row.minutes_so_far} min
                          {row.number_of_people > 1
                            ? ` · ${row.number_of_people} people`
                            : ""}
                        </p>
                      </div>
                      <PermissionGate module="helpdesk.visitor" action="change">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={`Sign ${row.name} out`}
                          onClick={() => signOut.mutate(row.visit)}
                          disabled={signOut.isPending}
                        >
                          <LogOut className="size-4" aria-hidden />
                        </Button>
                      </PermissionGate>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
