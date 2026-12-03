"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, LoadingState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { CreatePaperDialog } from "@/features/examinations/create-paper-dialog";
import { MarksEntry } from "@/features/examinations/marks-entry";
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { ApiError } from "@/services/client";
import { examinationsService } from "@/services/examinations";

export default function ExamDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const { can } = useAuth();
  const canSchedule = can("examinations.schedule", "add");
  const [paperId, setPaperId] = useState<string>("");
  const [classSection, setClassSection] = useState<string>("");

  const exam = useQuery({
    queryKey: ["examinations", "exam", id],
    queryFn: () => examinationsService.getExam(id),
    enabled: Number.isFinite(id),
  });

  const papers = useQuery({
    queryKey: ["examinations", "papers", id],
    queryFn: () => examinationsService.listPapers({ exam: id, page_size: 100 }),
    enabled: Number.isFinite(id),
  });

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const results = useQuery({
    queryKey: ["examinations", "results", id, classSection],
    queryFn: () => examinationsService.classResults(id, Number(classSection)),
    enabled: Boolean(classSection) && Number.isFinite(id),
  });

  if (exam.isLoading) return <LoadingState label="Loading exam…" />;
  if (exam.isError) {
    return <ErrorState message="Could not load this exam." onRetry={() => exam.refetch()} />;
  }

  const data = exam.data!;

  return (
    <>
      <PageHeader
        title={data.name}
        description={`${data.academic_year_name}${data.term_name ? ` · ${data.term_name}` : ""}`}
        crumbs={[
          { label: "Examinations", href: "/examinations/exams" },
          { label: data.name },
        ]}
        actions={
          <Badge variant={data.is_published ? "default" : "outline"}>
            {data.is_published ? "Published" : "Draft"}
          </Badge>
        }
      />

      <div className="space-y-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <CardTitle>Marks entry</CardTitle>
            {canSchedule ? <CreatePaperDialog examId={id} /> : null}
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="paper">Paper</Label>
              <Select value={paperId} onValueChange={setPaperId}>
                <SelectTrigger id="paper" className="w-96">
                  <SelectValue placeholder="Select a paper" />
                </SelectTrigger>
                <SelectContent>
                  {papers.data?.results.map((paper) => (
                    <SelectItem key={paper.id} value={String(paper.id)}>
                      {paper.class_section_label} — {paper.subject_name} (out of{" "}
                      {paper.full_marks})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {papers.isLoading ? (
              <TableSkeleton rows={4} columns={4} />
            ) : (papers.data?.results.length ?? 0) === 0 ? (
              <EmptyState
                title="No papers yet"
                description="Add a paper per class and subject before entering marks."
              />
            ) : !paperId ? (
              <EmptyState
                title="Select a paper"
                description="Choose a paper to enter or correct its marks."
              />
            ) : (
              <MarksEntry paperId={Number(paperId)} />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Class results</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="res-class">Class</Label>
                <Select value={classSection} onValueChange={setClassSection}>
                  <SelectTrigger id="res-class" className="w-64">
                    <SelectValue placeholder="Select a class" />
                  </SelectTrigger>
                  <SelectContent>
                    {classSections.data?.results.map((cs) => (
                      <SelectItem key={cs.id} value={String(cs.id)}>
                        {cs.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              {classSection && results.isSuccess ? (
                <Button variant="outline" asChild>
                  <a
                    href={examinationsService.classResultsCsvUrl(
                      id,
                      Number(classSection)
                    )}
                  >
                    <Download className="size-4" aria-hidden /> Export CSV
                  </a>
                </Button>
              ) : null}
            </div>

            {!classSection ? (
              <EmptyState
                title="Select a class"
                description="Choose a class to see ranked results."
              />
            ) : results.isLoading ? (
              <TableSkeleton rows={5} columns={6} />
            ) : results.isError ? (
              <ErrorState
                message={results.error instanceof ApiError && results.error.isForbidden
                  ? "Full class results are available to the assigned class teacher or an exam approver."
                  : "Could not load results."}
                onRetry={() => results.refetch()}
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-16">Pos</TableHead>
                      <TableHead>Learner</TableHead>
                      <TableHead className="text-end">Obtained</TableHead>
                      <TableHead className="text-end">Possible</TableHead>
                      <TableHead className="text-end">%</TableHead>
                      <TableHead className="w-20">Grade</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {results.data?.map((row) => (
                      <TableRow key={row.enrolment}>
                        <TableCell className="tabular-figures">
                          {row.position ?? "—"}
                        </TableCell>
                        <TableCell className="font-medium">{row.learner}</TableCell>
                        <TableCell className="tabular-figures text-end">
                          {row.total_obtained}
                        </TableCell>
                        <TableCell className="tabular-figures text-end">
                          {row.total_possible}
                        </TableCell>
                        <TableCell className="tabular-figures text-end">
                          {row.percentage ?? "—"}
                        </TableCell>
                        <TableCell>{row.grade ?? "—"}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
