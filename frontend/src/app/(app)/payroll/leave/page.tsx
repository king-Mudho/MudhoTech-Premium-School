"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { RequestLeaveDialog } from "@/features/payroll/request-leave-dialog";
import { LeaveTypesDialog } from "@/features/payroll/leave-types-dialog";
import { LeaveAllocationDialog } from "@/features/payroll/leave-allocation-dialog";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { payrollService } from "@/services/payroll";
import { LEAVE_STATUS_LABEL, type LeaveStatus } from "@/types/payroll";

const STATUS_VARIANT: Record<LeaveStatus, "default" | "secondary" | "outline"> = {
  pending: "outline",
  approved: "default",
  rejected: "secondary",
  cancelled: "secondary",
};

export default function LeavePage() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("pending");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const filters = { status: status === "all" ? undefined : status, search: search.trim() || undefined, page, page_size: 50 };

  const requests = useQuery({
    queryKey: ["payroll", "leave-requests", filters],
    queryFn: () => payrollService.listLeaveRequests(filters),
  });

  const decide = useMutation({
    mutationFn: ({ id, approve }: { id: number; approve: boolean }) =>
      payrollService.decideLeave(id, approve),
    onSuccess: (request) => {
      toast.success(
        `${request.staff_name}'s leave ${LEAVE_STATUS_LABEL[request.status].toLowerCase()}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["payroll"] });
      setPage(1);
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not decide the request."
      ),
  });

  const rows = requests.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Leave"
        description="Half-days work, requests cannot overlap, and unpaid leave actually reaches the payslip."
        crumbs={[{ label: "Payroll" }, { label: "Leave" }]}
        actions={<><PermissionGate module="payroll.leave_type" action="view"><LeaveAllocationDialog /></PermissionGate><PermissionGate module="payroll.leave_type" action="add"><LeaveTypesDialog /></PermissionGate><PermissionGate module="payroll.leave" action="add"><RequestLeaveDialog onCreated={() => { setStatus("pending"); setSearch(""); setPage(1); }} /></PermissionGate></>}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="lv-status">Status</Label>
              <Select value={status} onValueChange={(value) => { setStatus(value); setPage(1); }}>
                <SelectTrigger id="lv-status" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  {Object.entries(LEAVE_STATUS_LABEL).map(([value, label]) => (
                    <SelectItem key={value} value={value}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2"><Label htmlFor="leave-search">Search</Label><Input id="leave-search" className="w-72" placeholder="Employee name or number" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></div>
          </div>

          {requests.isLoading ? (
            <TableSkeleton rows={6} columns={6} />
          ) : requests.isError ? (
            <ErrorState
              message="Could not load leave requests."
              onRetry={() => requests.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing to show"
              description="No leave requests match this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Employee</TableHead>
                    <TableHead className="w-40">Type</TableHead>
                    <TableHead className="w-52">Dates</TableHead>
                    <TableHead className="w-20 text-end">Days</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="w-40" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((request) => (
                    <TableRow key={request.id}>
                      <TableCell>{request.staff_name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {request.leave_type_name}
                      </TableCell>
                      <TableCell className="tabular-figures">
                        {request.start_date} → {request.end_date}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {request.days}
                      </TableCell>
                      <TableCell>
                        <Badge variant={STATUS_VARIANT[request.status]}>
                          {LEAVE_STATUS_LABEL[request.status]}
                        </Badge>
                      </TableCell>
                      <TableCell className="space-x-1 text-end">
                        {request.status === "pending" ? (
                          <PermissionGate module="payroll.leave" action="approve">
                            <Button
                              size="sm"
                              disabled={decide.isPending}
                              onClick={() =>
                                decide.mutate({ id: request.id, approve: true })
                              }
                            >
                              Approve
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              disabled={decide.isPending}
                              onClick={() =>
                                decide.mutate({ id: request.id, approve: false })
                              }
                            >
                              Reject
                            </Button>
                          </PermissionGate>
                        ) : request.decided_by_name ? (
                          <span className="text-xs text-muted-foreground">
                            by {request.decided_by_name}
                          </span>
                        ) : null}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
          {requests.data && <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-muted-foreground"><span>{requests.data.count} requests</span><div className="flex items-center gap-2"><Button variant="outline" size="sm" disabled={page <= 1 || requests.isFetching} onClick={() => setPage((value) => value - 1)}>Previous</Button><span>Page {requests.data.page} of {requests.data.total_pages}</span><Button variant="outline" size="sm" disabled={page >= requests.data.total_pages || requests.isFetching} onClick={() => setPage((value) => value + 1)}>Next</Button></div></div>}
        </CardContent>
      </Card>
    </>
  );
}
