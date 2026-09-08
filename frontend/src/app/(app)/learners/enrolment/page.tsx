"use client";

/**
 * Enrolments — who is in which class, in which year.
 *
 * ★ The hinge of the whole schema. Fees, results and attendance all attach to
 * the enrolment rather than to the learner, so a mark or a charge is anchored to
 * the year and class it belongs to. Legacy's `student_session` did the same job
 * and had no foreign keys behind it: **268 of 274 rows in one dump point at a
 * learner who was deleted**, carrying that learner's fees and marks with them.
 *
 * BR-LRN-011 — one enrolment per learner per year — is a database constraint
 * here, so the list cannot show the same child twice for one year.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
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
import { academicsService } from "@/services/academics";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";

const ALL = "all";

export default function EnrolmentPage() {
  const [search, setSearch] = useState("");
  const [year, setYear] = useState(ALL);
  const [classSection, setClassSection] = useState(ALL);
  const [page, setPage] = useState(1);

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 100 }),
  });
  const sections = useQuery({
    queryKey: ["academics", "class-sections", "all"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const enrolments = useQuery({
    queryKey: ["learners", "enrolments", search, year, classSection, page],
    queryFn: () =>
      learnersService.listEnrolments({
        search: search || undefined,
        academic_year: year === ALL ? undefined : Number(year),
        class_section: classSection === ALL ? undefined : Number(classSection),
        page,
      }),
    placeholderData: keepPreviousData,
  });

  function reset<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setPage(1);
    };
  }

  const rows = enrolments.data?.results ?? [];
  const totalPages = enrolments.data?.total_pages ?? 1;

  return (
    <>
      <PageHeader
        title="Enrolment"
        description="Who is in which class, in which year. Fees and results hang off these rows."
        crumbs={[{ label: "Learners" }, { label: "Enrolment" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="enrolment-search">Search</Label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="enrolment-search"
                  value={search}
                  onChange={(e) => reset(setSearch)(e.target.value)}
                  placeholder="Learner or admission no."
                  className="w-72 ps-8"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="enrolment-year">Year</Label>
              <Select value={year} onValueChange={reset(setYear)}>
                <SelectTrigger id="enrolment-year" className="w-40">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>All years</SelectItem>
                  {years.data?.results.map((row) => (
                    <SelectItem key={row.id} value={String(row.id)}>
                      {row.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label htmlFor="enrolment-class">Class</Label>
              <Select value={classSection} onValueChange={reset(setClassSection)}>
                <SelectTrigger id="enrolment-class" className="w-52">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>All classes</SelectItem>
                  {sections.data?.results.map((row) => (
                    <SelectItem key={row.id} value={String(row.id)}>
                      {row.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          {enrolments.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : enrolments.isError ? (
            <ErrorState
              message="Could not load enrolments."
              onRetry={() => enrolments.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No enrolments"
              description="Admit a learner, or widen the filters above."
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Admission</TableHead>
                      <TableHead>Learner</TableHead>
                      <TableHead className="w-40">Class</TableHead>
                      <TableHead className="w-28">Year</TableHead>
                      <TableHead className="w-24">Roll</TableHead>
                      <TableHead className="w-32">Enrolled</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((enrolment) => (
                      <TableRow key={enrolment.id}>
                        <TableCell className="tabular-figures">
                          {enrolment.admission_no}
                        </TableCell>
                        <TableCell className="font-medium">
                          {enrolment.learner_name}
                          {!enrolment.is_active ? (
                            <Badge variant="outline" className="ms-2">
                              Inactive
                            </Badge>
                          ) : null}
                        </TableCell>
                        <TableCell>{enrolment.class_section_label}</TableCell>
                        <TableCell>{enrolment.academic_year_name}</TableCell>
                        <TableCell className="tabular-figures">
                          {enrolment.roll_no || "—"}
                        </TableCell>
                        <TableCell className="tabular-figures">
                          {enrolment.enrolled_on}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {enrolments.data?.count} enrolment
                  {enrolments.data?.count === 1 ? "" : "s"}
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
