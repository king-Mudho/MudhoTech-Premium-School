"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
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
import { examinationsService } from "@/services/examinations";

interface Draft {
  marks: string;
  present: boolean;
}

export function MarksEntry({ paperId }: { paperId: number }) {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canEnter = can("examinations.mark", "change");

  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [seededFor, setSeededFor] = useState<number | null>(null);

  const paper = useQuery({
    queryKey: ["examinations", "paper", paperId],
    queryFn: () => examinationsService.getPaper(paperId),
  });

  const sheet = useQuery({
    queryKey: ["examinations", "marks-sheet", paperId],
    queryFn: () => examinationsService.marksSheet(paperId),
  });

  // Seed during render, not in an effect.
  if (sheet.data && seededFor !== paperId) {
    setSeededFor(paperId);
    setDrafts(
      Object.fromEntries(
        sheet.data.map((row) => [
          row.enrolment,
          { marks: row.marks_obtained ?? "", present: row.was_present },
        ])
      )
    );
  }

  const save = useMutation({
    mutationFn: () =>
      examinationsService.recordMarks(
        paperId,
        Object.entries(drafts).map(([enrolment, draft]) => ({
          enrolment: Number(enrolment),
          was_present: draft.present,
          // Absent learners send no mark at all — never a zero (BR-EXM-006).
          marks_obtained: draft.present && draft.marks !== "" ? draft.marks : null,
        }))
      ),
    onSuccess: (result) => {
      toast.success(`Marks saved — ${result.created} added, ${result.updated} updated.`);
      queryClient.invalidateQueries({ queryKey: ["examinations"] });
    },
    onError: (error) => {
      // 409 when a mark exceeds the paper's full mark.
      toast.error(
        error instanceof ApiError ? error.message : "Could not save the marks."
      );
    },
  });

  const fullMarks = paper.data?.full_marks;

  if (sheet.isLoading || paper.isLoading) return <TableSkeleton rows={8} columns={4} />;
  if (sheet.isError) {
    return (
      <ErrorState
        message={sheet.error instanceof ApiError && sheet.error.isForbidden
          ? "You are not assigned to this paper. Ask an administrator to check your subject allocation."
          : "Could not load the marks sheet."}
        onRetry={() => sheet.refetch()}
      />
    );
  }
  if ((sheet.data?.length ?? 0) === 0) {
    return (
      <EmptyState
        title="No learners enrolled"
        description="This paper's class has no active enrolments for the year."
      />
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        Out of <span className="tabular-figures font-medium">{fullMarks}</span>. Marks
        above the full mark are rejected. Untick <em>Present</em> for a learner who
        did not sit the paper — that records an absence, not a zero.
      </p>

      <div className="overflow-x-auto rounded-md border">
        <Table className="financial">
          <TableHeader>
            <TableRow>
              <TableHead className="w-16">Roll</TableHead>
              <TableHead>Learner</TableHead>
              <TableHead className="w-24">Present</TableHead>
              <TableHead className="w-32">Marks</TableHead>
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
                  <TableCell>
                    <span className="font-medium">{row.learner_name}</span>
                    <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                      {row.admission_no}
                    </span>
                  </TableCell>
                  <TableCell>
                    <Checkbox
                      checked={draft?.present ?? true}
                      disabled={!canEnter}
                      aria-label={`${row.learner_name} was present`}
                      onCheckedChange={(checked) =>
                        setDrafts((prev) => ({
                          ...prev,
                          [row.enrolment]: {
                            marks: checked === true ? prev[row.enrolment]?.marks ?? "" : "",
                            present: checked === true,
                          },
                        }))
                      }
                    />
                  </TableCell>
                  <TableCell>
                    <Input
                      value={draft?.marks ?? ""}
                      disabled={!canEnter || !(draft?.present ?? true)}
                      inputMode="decimal"
                      placeholder={draft?.present === false ? "Absent" : "—"}
                      aria-label={`Marks for ${row.learner_name}`}
                      className="tabular-figures"
                      onChange={(e) =>
                        setDrafts((prev) => ({
                          ...prev,
                          [row.enrolment]: {
                            marks: e.target.value,
                            present: prev[row.enrolment]?.present ?? true,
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

      {canEnter ? (
        <div className="flex justify-end">
          <Button onClick={() => save.mutate()} disabled={save.isPending}>
            <Save className="size-4" aria-hidden />
            {save.isPending ? "Saving…" : "Save marks"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
