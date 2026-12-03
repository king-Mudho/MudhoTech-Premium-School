"use client";

/**
 * The guardian register.
 *
 * ★ A guardian is a person here, not thirty columns on a learner row. Legacy
 * kept `father_name`, `mother_name`, `guardian_name` and their phones,
 * occupations and photos **on `students`**, so a family with three children had
 * the same parent typed in three times, with three spellings, and changing a
 * phone number meant editing three learners and hoping you found them all.
 *
 * `learner_count` is the column that makes that visible: a guardian with three
 * learners behind them is one row, once.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search, Users } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { learnersService } from "@/services/learners";
import { ProvisionPortalLogin } from "@/features/learners/provision-portal-login";
import { EditGuardian } from "@/features/learners/edit-guardian";
import { useAuth } from "@/providers/auth-provider";

export default function GuardiansPage() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const { can } = useAuth();

  const guardians = useQuery({
    queryKey: ["learners", "guardians", search, page],
    queryFn: () =>
      learnersService.listGuardians({ search: search || undefined, page }),
    placeholderData: keepPreviousData,
  });

  const totalPages = guardians.data?.total_pages ?? 1;
  const rows = guardians.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Guardians"
        description="One record per person, however many learners they have."
        crumbs={[{ label: "Learners" }, { label: "Guardians" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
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
              placeholder="Name, phone or email"
              aria-label="Search guardians"
              className="w-80 ps-8"
            />
          </div>

          {guardians.isLoading ? (
            <TableSkeleton rows={8} columns={5} />
          ) : guardians.isError ? (
            <ErrorState
              message="Could not load guardians."
              onRetry={() => guardians.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No guardians"
              description={
                search
                  ? "Nobody matches that search."
                  : "Open a learner record and choose Link guardian to add or reuse a guardian."
              }
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Name</TableHead>
                      <TableHead className="w-40">Phone</TableHead>
                      <TableHead>Email</TableHead>
                      <TableHead className="w-40">Occupation</TableHead>
                      <TableHead className="w-28 text-end">Learners</TableHead>
                      <TableHead>Portal login</TableHead>
                      <TableHead>Details</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((guardian) => (
                      <TableRow key={guardian.id}>
                        <TableCell className="font-medium">
                          {guardian.full_name}
                          {!guardian.is_active ? (
                            <Badge variant="outline" className="ms-2">
                              Inactive
                            </Badge>
                          ) : null}
                        </TableCell>
                        <TableCell className="tabular-figures">
                          {guardian.phone || "—"}
                        </TableCell>
                        <TableCell>{guardian.email || "—"}</TableCell>
                        <TableCell>{guardian.occupation || "—"}</TableCell>
                        <TableCell className="text-end">
                          <span className="inline-flex items-center gap-1 tabular-figures">
                            <Users
                              className="size-3.5 text-muted-foreground"
                              aria-hidden
                            />
                            {guardian.learner_count}
                          </span>
                        </TableCell>
                        <TableCell>{guardian.username ? guardian.username : guardian.is_active && can("learners.guardian", "change") && can("administration.user", "approve") ? <ProvisionPortalLogin kind="guardians" id={guardian.id} name={guardian.full_name} /> : "Not created"}</TableCell>
                        <TableCell>{can("learners.guardian", "change") ? <EditGuardian guardian={guardian} /> : "—"}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {guardians.data?.count} guardian
                  {guardians.data?.count === 1 ? "" : "s"}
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
