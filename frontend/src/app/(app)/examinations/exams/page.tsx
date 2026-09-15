"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { CreateExamDialog } from "@/features/examinations/create-exam-dialog";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { examinationsService } from "@/services/examinations";
import { settingsService } from "@/services/settings";

export default function ExamsPage() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canPublish = can("examinations.exam", "approve");
  const canCreate = can("examinations.exam", "add");

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const yearId = context.data?.academic_year?.id;

  const exams = useQuery({
    queryKey: ["examinations", "exams", yearId],
    queryFn: () =>
      examinationsService.listExams({ academic_year: yearId, page_size: 100 }),
    enabled: Boolean(yearId),
  });

  const publish = useMutation({
    mutationFn: ({ id, next }: { id: number; next: boolean }) =>
      examinationsService.publish(id, next),
    onSuccess: (exam) => {
      toast.success(
        exam.is_published
          ? `${exam.name} published — report cards are now available.`
          : `${exam.name} unpublished.`
      );
      queryClient.invalidateQueries({ queryKey: ["examinations"] });
    },
    onError: (error) =>
      toast.error(error instanceof ApiError ? error.message : "Could not update."),
  });

  return (
    <>
      <PageHeader
        title="Examinations"
        description="Exams and their papers. Results stay hidden from report cards until an exam is published."
        crumbs={[{ label: "Examinations" }]}
        actions={canCreate ? <CreateExamDialog /> : null}
      />

      <Card>
        <CardContent className="pt-6">
          {exams.isLoading ? (
            <TableSkeleton rows={5} columns={5} />
          ) : exams.isError ? (
            <ErrorState
              message="Could not load exams."
              onRetry={() => exams.refetch()}
            />
          ) : (exams.data?.results.length ?? 0) === 0 ? (
            <EmptyState
              title="No exams yet"
              description="Create an exam, then add a paper per class and subject."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Exam</TableHead>
                    <TableHead className="w-32">Term</TableHead>
                    <TableHead className="w-24 text-end">Papers</TableHead>
                    <TableHead className="w-32">Status</TableHead>
                    <TableHead className="w-40 text-end">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {exams.data?.results.map((exam) => (
                    <TableRow key={exam.id}>
                      <TableCell>
                        <Link
                          href={`/examinations/exams/${exam.id}`}
                          className="font-medium underline-offset-4 hover:underline"
                        >
                          {exam.name}
                        </Link>
                      </TableCell>
                      <TableCell>{exam.term_name ?? "—"}</TableCell>
                      <TableCell className="tabular-figures text-end">
                        {exam.paper_count}
                      </TableCell>
                      <TableCell>
                        <Badge variant={exam.is_published ? "default" : "outline"}>
                          {exam.is_published ? "Published" : "Draft"}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end">
                        {canPublish ? (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={publish.isPending}
                            onClick={() =>
                              publish.mutate({
                                id: exam.id,
                                next: !exam.is_published,
                              })
                            }
                          >
                            {exam.is_published ? "Unpublish" : "Publish"}
                          </Button>
                        ) : null}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
