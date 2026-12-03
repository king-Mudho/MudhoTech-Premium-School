"use client";

/**
 * Library membership.
 *
 * ★ A member is a real foreign key to a learner **or** a staff member, and the
 * model enforces exactly one. Legacy's `book_issues` carried a free-text name
 * and no link at all, so "who has this book" could not be answered by query —
 * only by reading the string somebody typed.
 *
 * `books_on_loan` is counted from live loans, not stored, so it cannot drift
 * away from the loans themselves.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { AddMemberDialog } from "@/features/library/add-member-dialog";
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
import { libraryService } from "@/services/library";
import { MEMBER_STATUS_LABEL, type MemberStatus } from "@/types/library";

const ALL = "all";

const STATUS_VARIANT: Record<MemberStatus, "default" | "secondary" | "outline"> = {
  active: "default",
  suspended: "secondary",
  closed: "outline",
};

export default function LibraryMembersPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState(ALL);
  const [page, setPage] = useState(1);

  const members = useQuery({
    queryKey: ["library", "members", search, status, page],
    queryFn: () =>
      libraryService.listMembers({
        search: search || undefined,
        status: status === ALL ? undefined : status,
        page,
      }),
    placeholderData: keepPreviousData,
  });

  const rows = members.data?.results ?? [];
  const totalPages = members.data?.total_pages ?? 1;

  return (
    <>
      <PageHeader
        title="Library Members"
        description="Who may borrow, and how much they have out."
        crumbs={[{ label: "Library" }, { label: "Members" }]}
        actions={<PermissionGate module="library.member" action="add"><AddMemberDialog /></PermissionGate>}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="member-search">Search</Label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="member-search"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Card number or name"
                  className="w-72 ps-8"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="member-status">Status</Label>
              <Select
                value={status}
                onValueChange={(value) => {
                  setStatus(value);
                  setPage(1);
                }}
              >
                <SelectTrigger id="member-status" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>All statuses</SelectItem>
                  {(Object.keys(MEMBER_STATUS_LABEL) as MemberStatus[]).map(
                    (value) => (
                      <SelectItem key={value} value={value}>
                        {MEMBER_STATUS_LABEL[value]}
                      </SelectItem>
                    )
                  )}
                </SelectContent>
              </Select>
            </div>
          </div>

          {members.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : members.isError ? (
            <ErrorState
              message="Could not load members."
              onRetry={() => members.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No members"
              description="Enrol a learner or staff member to let them borrow."
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Card</TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead className="w-28">Kind</TableHead>
                      <TableHead className="w-32">Joined</TableHead>
                      <TableHead className="w-28 text-end">On loan</TableHead>
                      <TableHead className="w-28 text-end">Limit</TableHead>
                      <TableHead className="w-28">Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((member) => (
                      <TableRow key={member.id}>
                        <TableCell className="tabular-figures font-medium">
                          {member.card_no}
                        </TableCell>
                        <TableCell>{member.name}</TableCell>
                        <TableCell className="capitalize">{member.kind}</TableCell>
                        <TableCell className="tabular-figures">
                          {member.joined_on}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {member.books_on_loan}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {member.borrowing_limit}
                        </TableCell>
                        <TableCell>
                          <Badge variant={STATUS_VARIANT[member.status]}>
                            {MEMBER_STATUS_LABEL[member.status]}
                          </Badge>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {members.data?.count} member
                  {members.data?.count === 1 ? "" : "s"}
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
        </CardContent>
      </Card>
    </>
  );
}
