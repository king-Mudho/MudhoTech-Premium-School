"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Download, Search } from "lucide-react";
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
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { learnersService } from "@/services/learners";

const STATUS_OPTIONS = [
  { value: "all", label: "All learners" },
  { value: "true", label: "Active" },
  { value: "false", label: "Withdrawn" },
];

export function LearnerTable() {
  const { can } = useAuth();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("true");
  const [classSection, setClassSection] = useState("all");
  const [page, setPage] = useState(1);

  const filters = {
    search: search || undefined,
    is_active: status === "all" ? undefined : status,
    class_section: classSection === "all" ? undefined : classSection,
    page,
  };

  const learners = useQuery({
    queryKey: ["learners", "list", filters],
    queryFn: () => learnersService.list(filters),
    placeholderData: keepPreviousData,
  });

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const totalPages = learners.data?.total_pages ?? 1;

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
            placeholder="Search name or admission no."
            aria-label="Search learners"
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
            {STATUS_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <Select
          value={classSection}
          onValueChange={(v) => {
            setClassSection(v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-52" aria-label="Class">
            <SelectValue placeholder="All classes" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All classes</SelectItem>
            {classSections.data?.results.map((cs) => (
              <SelectItem key={cs.id} value={String(cs.id)}>
                {cs.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>

        <div className="ms-auto">
          {can("learners.report") ? (
            <Button variant="outline" size="sm" asChild>
              <a href={learnersService.exportUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          ) : null}
        </div>
      </div>

      {learners.isLoading ? (
        <TableSkeleton rows={8} columns={6} />
      ) : learners.isError ? (
        <ErrorState
          message="Could not load learners."
          onRetry={() => learners.refetch()}
        />
      ) : (learners.data?.results.length ?? 0) === 0 ? (
        <EmptyState
          title={search ? "No learners match that search" : "No learners yet"}
          description={
            search ? "Try a different name or admission number." : "Admit your first learner."
          }
        />
      ) : (
        <>
          <div className="overflow-x-auto rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-36">Admission no.</TableHead>
                  <TableHead>Name</TableHead>
                  <TableHead className="w-28">Gender</TableHead>
                  <TableHead className="w-40">Class</TableHead>
                  <TableHead className="w-32">House</TableHead>
                  <TableHead className="w-28">Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {learners.data?.results.map((learner) => (
                  <TableRow key={learner.id}>
                    <TableCell className="tabular-figures">
                      <Link
                        href={`/learners/${learner.id}`}
                        className="font-medium underline-offset-4 hover:underline"
                      >
                        {learner.admission_no}
                      </Link>
                    </TableCell>
                    <TableCell className="font-medium">{learner.full_name}</TableCell>
                    <TableCell className="capitalize text-muted-foreground">
                      {learner.gender}
                    </TableCell>
                    <TableCell>{learner.current_class ?? "—"}</TableCell>
                    <TableCell>{learner.house_name ?? "—"}</TableCell>
                    <TableCell>
                      <Badge variant={learner.is_active ? "secondary" : "outline"}>
                        {learner.is_active ? "Active" : "Withdrawn"}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          <div className="flex items-center justify-between text-sm text-muted-foreground">
            <span className="tabular-figures">
              {learners.data?.count} learner{learners.data?.count === 1 ? "" : "s"}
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
