"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Search } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { AssignHomeworkDialog } from "@/features/homework/assign-homework-dialog";
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { homeworkService } from "@/services/homework";
import { settingsService } from "@/services/settings";

export default function HomeworkPage() {
  const { can } = useAuth();
  const [search, setSearch] = useState("");
  const [classSection, setClassSection] = useState("all");
  const [page, setPage] = useState(1);

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const yearId = context.data?.academic_year?.id;

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const homework = useQuery({
    queryKey: ["homework", "list", search, classSection, page, yearId],
    queryFn: () =>
      homeworkService.list({
        search: search || undefined,
        class_section: classSection === "all" ? undefined : classSection,
        academic_year: yearId,
        page,
      }),
    enabled: Boolean(yearId),
    placeholderData: keepPreviousData,
  });

  const totalPages = homework.data?.total_pages ?? 1;

  return (
    <>
      <PageHeader
        title="Homework"
        description="Work set per class and subject, with completion recorded per learner."
        crumbs={[{ label: "Homework" }]}
        actions={
          can("homework.assignment", "add") ? <AssignHomeworkDialog /> : null
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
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
                placeholder="Search homework"
                aria-label="Search homework"
                className="w-64 ps-8"
              />
            </div>

            <Select
              value={classSection}
              onValueChange={(v) => {
                setClassSection(v);
                setPage(1);
              }}
            >
              <SelectTrigger className="w-56" aria-label="Class">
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
          </div>

          {context.isLoading ? (
            <TableSkeleton rows={3} columns={5} />
          ) : context.isError ? (
            <ErrorState message="Could not load the current academic year." onRetry={() => context.refetch()} />
          ) : !yearId ? (
            <EmptyState title="No current academic year" description="Set a current academic year in Academic Settings before viewing or assigning homework." />
          ) : homework.isLoading ? (
            <TableSkeleton rows={6} columns={5} />
          ) : homework.isError ? (
            <ErrorState
              message="Could not load homework."
              onRetry={() => homework.refetch()}
            />
          ) : (homework.data?.results.length ?? 0) === 0 ? (
            <EmptyState
              title={search ? "No homework matches" : "No homework set"}
              description={
                search
                  ? "Try a different search."
                  : "Set homework for a class to get started."
              }
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Title</TableHead>
                      <TableHead className="w-40">Class</TableHead>
                      <TableHead className="w-40">Subject</TableHead>
                      <TableHead className="w-32">Due</TableHead>
                      <TableHead className="w-28 text-end">Evaluated</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {homework.data?.results.map((item) => (
                      <TableRow key={item.id}>
                        <TableCell>
                          <Link
                            href={`/homework/${item.id}`}
                            className="font-medium underline-offset-4 hover:underline"
                          >
                            {item.title}
                          </Link>
                        </TableCell>
                        <TableCell>{item.class_section_label}</TableCell>
                        <TableCell>{item.subject_name}</TableCell>
                        <TableCell className="tabular-figures">
                          <span className="flex items-center gap-2">
                            {item.due_on}
                            {item.is_overdue ? (
                              <Badge variant="outline">Overdue</Badge>
                            ) : null}
                          </span>
                        </TableCell>
                        <TableCell className="tabular-figures text-end">
                          {item.evaluated_count}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {homework.data?.count} item
                  {homework.data?.count === 1 ? "" : "s"}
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
