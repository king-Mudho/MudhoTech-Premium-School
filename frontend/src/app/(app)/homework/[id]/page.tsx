"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { Save } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { ApiError } from "@/services/client";
import { homeworkService } from "@/services/homework";
import { SubmissionReview } from "@/features/homework/submission-review";
import {
  EVALUATION_STATUSES,
  type EvaluationStatus,
} from "@/types/homework";

interface Draft {
  status: EvaluationStatus | null;
  remark: string;
}

export default function HomeworkDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canEvaluate = can("homework.evaluation", "change");

  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [seeded, setSeeded] = useState(false);

  const homework = useQuery({
    queryKey: ["homework", "detail", id],
    queryFn: () => homeworkService.get(id),
    enabled: Number.isFinite(id),
  });

  const sheet = useQuery({
    queryKey: ["homework", "sheet", id],
    queryFn: () => homeworkService.evaluationSheet(id),
    enabled: Number.isFinite(id),
  });

  // Seed during render, not in an effect (see the attendance register for the
  // same pattern) — avoids an extra commit and a flash of empty selects.
  if (sheet.data && !seeded) {
    setSeeded(true);
    setDrafts(
      Object.fromEntries(
        sheet.data.map((row) => [
          row.enrolment,
          { status: row.status, remark: row.remark },
        ])
      )
    );
  }

  const save = useMutation({
    mutationFn: () =>
      homeworkService.evaluate(
        id,
        Object.entries(drafts)
          .filter(([, draft]) => draft.status !== null)
          .map(([enrolment, draft]) => ({
            enrolment: Number(enrolment),
            status: draft.status as EvaluationStatus,
            remark: draft.remark,
          }))
      ),
    onSuccess: (result) => {
      toast.success(
        `Saved — ${result.created} added, ${result.updated} updated.`
      );
      queryClient.invalidateQueries({ queryKey: ["homework"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not save evaluations."
      ),
  });

  if (homework.isLoading) return <LoadingState label="Loading homework…" />;
  if (homework.isError) {
    return (
      <ErrorState
        message="Could not load this homework."
        onRetry={() => homework.refetch()}
      />
    );
  }

  const data = homework.data!;

  return (
    <>
      <PageHeader
        title={data.title}
        description={`${data.class_section_label} · ${data.subject_name}`}
        crumbs={[{ label: "Homework", href: "/homework" }, { label: data.title }]}
      />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Details</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="space-y-3 text-sm">
              {(
                [
                  ["Class", data.class_section_label],
                  ["Subject", data.subject_name],
                  ["Set by", data.assigned_by_name ?? "—"],
                  ["Assigned", data.assigned_on],
                  ["Due", data.due_on],
                  ["Year", data.academic_year_name],
                ] as Array<[string, string]>
              ).map(([label, value]) => (
                <div key={label} className="flex justify-between gap-4">
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className="font-medium">{value}</dd>
                </div>
              ))}
              {data.is_overdue ? (
                <Badge variant="outline">Overdue</Badge>
              ) : null}
            </dl>
            {data.description ? (
              <p className="mt-4 whitespace-pre-wrap border-t pt-4 text-sm text-muted-foreground">
                {data.description}
              </p>
            ) : null}
            {data.attachment ? (
              <a className="mt-4 inline-block text-sm font-medium text-primary underline" href={homeworkService.attachmentUrl(data.id)}>
                Download attachment
              </a>
            ) : null}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Evaluation</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {sheet.isLoading ? (
              <LoadingState label="Loading learners…" />
            ) : sheet.isError ? (
              <ErrorState
                message="Could not load the evaluation sheet."
                onRetry={() => sheet.refetch()}
              />
            ) : (sheet.data?.length ?? 0) === 0 ? (
              <EmptyState
                title="No learners enrolled"
                description="This class has no active enrolments for the year."
              />
            ) : (
              <>
                <div className="overflow-x-auto rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-16">Roll</TableHead>
                        <TableHead>Learner</TableHead>
                        <TableHead className="w-48">Status</TableHead>
                        <TableHead>Remark</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {sheet.data?.map((row) => {
                        const draft = drafts[row.enrolment];
                        return (
                          <TableRow key={row.enrolment}>
                            <TableCell className="tabular-figures">
                              {row.roll_no || "—"}
                            </TableCell>
                            <TableCell className="font-medium">
                              {row.learner_name}
                            </TableCell>
                            <TableCell>
                              <Select
                                value={draft?.status ?? ""}
                                disabled={!canEvaluate}
                                onValueChange={(v) =>
                                  setDrafts((prev) => ({
                                    ...prev,
                                    [row.enrolment]: {
                                      status: v as EvaluationStatus,
                                      remark: prev[row.enrolment]?.remark ?? "",
                                    },
                                  }))
                                }
                              >
                                <SelectTrigger
                                  aria-label={`Status for ${row.learner_name}`}
                                >
                                  <SelectValue placeholder="Not evaluated" />
                                </SelectTrigger>
                                <SelectContent>
                                  {EVALUATION_STATUSES.map((s) => (
                                    <SelectItem key={s.value} value={s.value}>
                                      {s.label}
                                    </SelectItem>
                                  ))}
                                </SelectContent>
                              </Select>
                            </TableCell>
                            <TableCell>
                              <Input
                                value={draft?.remark ?? ""}
                                disabled={!canEvaluate}
                                placeholder="Optional"
                                aria-label={`Remark for ${row.learner_name}`}
                                onChange={(e) =>
                                  setDrafts((prev) => ({
                                    ...prev,
                                    [row.enrolment]: {
                                      status: prev[row.enrolment]?.status ?? null,
                                      remark: e.target.value,
                                    },
                                  }))
                                }
                              />
                            </TableCell>
                          </TableRow>
                        );
                      })}
                    </TableBody>
                  </Table>
                </div>

                {canEvaluate ? (
                  <div className="flex justify-end">
                    <Button onClick={() => save.mutate()} disabled={save.isPending}>
                      <Save className="size-4" aria-hidden />
                      {save.isPending ? "Saving…" : "Save evaluations"}
                    </Button>
                  </div>
                ) : null}
              </>
            )}
          </CardContent>
        </Card>
        <SubmissionReview homeworkId={id} />
      </div>
    </>
  );
}
