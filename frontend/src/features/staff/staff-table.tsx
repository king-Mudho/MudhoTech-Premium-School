"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Search } from "lucide-react";
import { useState } from "react";

import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { staffService } from "@/services/staff";

export function StaffTable() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("true");
  const [department, setDepartment] = useState("all");
  const [page, setPage] = useState(1);

  const filters = {
    search: search || undefined,
    is_active: status === "all" ? undefined : status,
    department: department === "all" ? undefined : department,
    page,
  };

  const staff = useQuery({
    queryKey: ["staff", "list", filters],
    queryFn: () => staffService.list(filters),
    placeholderData: keepPreviousData,
  });

  const departments = useQuery({
    queryKey: ["staff", "departments"],
    queryFn: () => staffService.listDepartments({ page_size: 100 }),
  });

  const totalPages = staff.data?.total_pages ?? 1;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative">
          <Search
            className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
            aria-hidden
          />
          <Input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search name or employee ID"
            aria-label="Search staff"
            className="w-72 ps-8"
          />
        </div>

        <Select
          value={status}
          onValueChange={(v) => {
            setStatus(v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-40" aria-label="Status">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All staff</SelectItem>
            <SelectItem value="true">Serving</SelectItem>
            <SelectItem value="false">Left</SelectItem>
          </SelectContent>
        </Select>

        <Select
          value={department}
          onValueChange={(v) => {
            setDepartment(v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-56" aria-label="Department">
            <SelectValue placeholder="All departments" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All departments</SelectItem>
            {departments.data?.results.map((d) => (
              <SelectItem key={d.id} value={String(d.id)}>
                {d.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>

      {staff.isLoading ? (
        <TableSkeleton rows={8} columns={6} />
      ) : staff.isError ? (
        <ErrorState message="Could not load staff." onRetry={() => staff.refetch()} />
      ) : (staff.data?.results.length ?? 0) === 0 ? (
        <EmptyState
          title={search ? "No staff match that search" : "No staff yet"}
          description={search ? "Try a different name or ID." : "Onboard your first staff member."}
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-32">Employee ID</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead className="w-48">Department</TableHead>
                  <TableHead className="w-44">Designation</TableHead>
                  <TableHead>Roles</TableHead>
                  <TableHead className="w-24">Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {staff.data?.results.map((member) => (
                  <TableRow key={member.id}>
                    <TableCell className="tabular-figures">
                      <Link
                        href={`/staff/${member.id}`}
                        className="font-medium underline-offset-4 hover:underline"
                      >
                        {member.employee_id}
                      </Link>
                    </TableCell>
                    <TableCell className="font-medium">{member.full_name}</TableCell>
                    <TableCell>{member.department_name ?? "—"}</TableCell>
                    <TableCell>{member.designation_name ?? "—"}</TableCell>
                    <TableCell>
                      <div className="flex flex-wrap gap-1">
                        {member.role_names.length === 0 ? (
                          <span className="text-sm text-muted-foreground">None</span>
                        ) : (
                          member.role_names.map((role) => (
                            <Badge key={role} variant="secondary">
                              {role}
                            </Badge>
                          ))
                        )}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge variant={member.is_active ? "secondary" : "outline"}>
                        {member.is_active ? "Serving" : "Left"}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span className="tabular-figures">
              {staff.data?.count} staff member{staff.data?.count === 1 ? "" : "s"}
            </span>
            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </Button>
              <span className="tabular-figures">
                Page {page} of {totalPages}
              </span>
              <Button
                size="sm"
                variant="outline"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
