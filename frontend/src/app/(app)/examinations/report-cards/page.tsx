"use client";

/**
 * One learner's report card for one exam.
 *
 * ★ Two things here are new rather than rebuilt.
 *
 * **Publication.** Legacy had no publish concept at all — a result was visible
 * to whoever could reach the screen the moment a teacher typed it, including
 * half-entered papers and marks still being checked. `report_card` refuses an
 * unpublished exam, so an exam has to be released before anyone can read a card
 * from it. That refusal is surfaced here rather than shown as an error.
 *
 * **Absence.** A learner who did not sit a paper has no mark and is not scored
 * out of the full mark. Legacy stored 0 and counted it, so absence and scoring
 * nothing were the same thing and both dragged the average down.
 */

import { useQuery } from "@tanstack/react-query";
import { Printer, Search } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { ApiError } from "@/services/client";
import { reportResult } from "@/lib/report-result.mjs";
import { examinationsService } from "@/services/examinations";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";

export default function ReportCardsPage() {
  const [examId, setExamId] = useState<string>("");
  const [search, setSearch] = useState("");
  const [enrolmentId, setEnrolmentId] = useState<number | null>(null);
  const [learnerLabel, setLearnerLabel] = useState("");

  const context = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext, staleTime: 5 * 60_000 });

  const exams = useQuery({
    queryKey: ["examinations", "exams", "for-cards"],
    queryFn: () => examinationsService.listExams({ page_size: 100 }),
  });

  const enrolments = useQuery({
    queryKey: ["learners", "enrolments", "for-cards", search],
    queryFn: () => learnersService.listEnrolments({ search, page_size: 10 }),
    enabled: search.trim().length >= 2,
  });

  const card = useQuery({
    queryKey: ["examinations", "report-card", enrolmentId, examId],
    queryFn: () =>
      examinationsService.reportCard(enrolmentId as number, Number(examId)),
    enabled: enrolmentId !== null && examId !== "",
    retry: false,
  });

  const chosenExam = exams.data?.results.find((e) => String(e.id) === examId);
  const data = card.data;

  return (
    <>
      <PageHeader
        title="Report Cards"
        description="One learner, one exam. Released exams only."
        crumbs={[{ label: "Examinations" }, { label: "Report Cards" }]}
        actions={data ? <Button variant="outline" onClick={() => window.print()}><Printer aria-hidden className="size-4" /> Print report card</Button> : null}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="card-exam">Exam</Label>
              <Select value={examId} onValueChange={setExamId}>
                <SelectTrigger id="card-exam" className="w-72">
                  <SelectValue placeholder="Choose an exam" />
                </SelectTrigger>
                <SelectContent>
                  {exams.data?.results.map((exam) => (
                    <SelectItem key={exam.id} value={String(exam.id)}>
                      {exam.name} · {exam.academic_year_name}
                      {exam.is_published ? "" : " (not released)"}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              <Label htmlFor="card-learner">Learner</Label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="card-learner"
                  value={learnerLabel || search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setLearnerLabel("");
                    setEnrolmentId(null);
                  }}
                  placeholder="Name or admission number"
                  className="w-80 ps-8"
                />
              </div>
            </div>
          </div>

          {chosenExam && !chosenExam.is_published ? (
            <p className="rounded-md border border-amber-500/40 bg-amber-500/5 p-3 text-sm">
              <strong>{chosenExam.name} has not been released.</strong> Marks may
              already be entered, but a report card cannot be produced until
              somebody publishes the exam. Entering a mark and releasing it are
              two different acts.
            </p>
          ) : null}

          {search.trim().length >= 2 && enrolmentId === null ? (
            enrolments.isLoading ? (
              <TableSkeleton rows={3} columns={2} />
            ) : (enrolments.data?.results.length ?? 0) === 0 ? (
              <p className="text-sm text-muted-foreground">
                Nobody matches that search.
              </p>
            ) : (
              <ul className="divide-y rounded-md border">
                {enrolments.data?.results.map((enrolment) => (
                  <li key={enrolment.id}>
                    <button
                      type="button"
                      className="flex w-full items-center justify-between px-4 py-2 text-start text-sm hover:bg-muted"
                      onClick={() => {
                        setEnrolmentId(enrolment.id);
                        setLearnerLabel(
                          `${enrolment.learner_name} (${enrolment.class_section_label})`
                        );
                      }}
                    >
                      <span>
                        {enrolment.learner_name}
                        <span className="ms-2 text-muted-foreground">
                          {enrolment.class_section_label} ·{" "}
                          {enrolment.academic_year_name}
                        </span>
                      </span>
                      <span className="tabular-figures text-muted-foreground">
                        {enrolment.admission_no}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )
          ) : null}
        </CardContent>
      </Card>

      {enrolmentId === null || examId === "" ? (
        <Card>
          <CardContent className="pt-6">
            <EmptyState
              title="Nothing chosen yet"
              description="Pick an exam and a learner to see a card."
            />
          </CardContent>
        </Card>
      ) : card.isLoading ? (
        <Card>
          <CardContent className="pt-6">
            <TableSkeleton rows={6} columns={5} />
          </CardContent>
        </Card>
      ) : card.isError ? (
        <Card>
          <CardContent className="pt-6">
            <ErrorState
              message={
                card.error instanceof ApiError
                  ? card.error.message
                  : "Could not load the report card."
              }
              onRetry={() => card.refetch()}
            />
          </CardContent>
        </Card>
      ) : data ? (
        <Card className="print-region">
          <CardHeader>
            <div className="hidden border-b-2 border-[#0466c1] pb-4 print:block">
              {context.data?.school_name ? <p className="mb-2 text-sm font-bold">{context.data.school_name}</p> : null}
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#0466c1]">Academic record</p>
              <h1 className="mt-1 text-2xl font-bold">Report card</h1>
            </div>
            <CardTitle className="text-base">
              {data.learner}
              <span className="ms-2 tabular-figures text-sm font-normal text-muted-foreground">
                {data.admission_no}
              </span>
            </CardTitle>
            <p className="text-sm text-muted-foreground">
              {data.exam} · {data.class_section} · {data.academic_year}
              {data.term ? ` · ${data.term}` : ""}
            </p>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Subject</TableHead>
                    <TableHead className="text-end">Mark</TableHead>
                    <TableHead className="text-end">Out of</TableHead>
                    <TableHead className="text-end">Percentage</TableHead>
                    <TableHead className="w-24">Grade</TableHead>
                    <TableHead className="w-24">Result</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.subjects.map((subject) => (
                    <TableRow key={subject.subject}>
                      <TableCell>{subject.subject}</TableCell>
                      <TableCell className="text-end tabular-figures">
                        {subject.was_present ? subject.marks_obtained ?? "—" : "—"}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {subject.full_marks}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {subject.percentage ? `${subject.percentage}%` : "—"}
                      </TableCell>
                      <TableCell>{subject.grade ?? "—"}</TableCell>
                      <TableCell>
                        <Badge variant={reportResult(subject) === "Pass" ? "default" : "secondary"}>{reportResult(subject)}</Badge>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>

            <dl className="grid gap-4 sm:grid-cols-4">
              <div>
                <dt className="text-sm text-muted-foreground">Total</dt>
                <dd className="text-lg font-medium tabular-figures">
                  {data.total_obtained} / {data.total_possible}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">Percentage</dt>
                <dd className="text-lg font-medium tabular-figures">
                  {data.overall_percentage ? `${data.overall_percentage}%` : "—"}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">Grade</dt>
                <dd className="text-lg font-medium">
                  {data.overall_grade ?? "—"}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">Papers</dt>
                <dd className="text-lg font-medium tabular-figures">
                  {data.subjects_sat} sat, {data.subjects_absent} absent
                </dd>
              </div>
            </dl>

            <p className="text-xs text-muted-foreground">
              Totals and percentages include papers with recorded marks only.
              Absent and unmarked papers are excluded.
            </p>
          </CardContent>
        </Card>
      ) : null}
    </>
  );
}
