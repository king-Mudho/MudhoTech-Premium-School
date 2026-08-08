"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarOff, Save } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import {
  EmptyState,
  ErrorState,
  TableSkeleton,
} from "@/components/shared/states";
import { Button } from "@/components/ui/button";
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
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { attendanceService } from "@/services/attendance";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";
import { cn } from "@/lib/utils";

/** Local edit state for one row before it is saved. */
interface Draft {
  attendance_type: number | null;
  remark: string;
}

const today = () => new Date().toISOString().slice(0, 10);

export function AttendanceRegister() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canMark = can("attendance.learner", "add");

  const [classSection, setClassSection] = useState<string>("");
  const [date, setDate] = useState<string>(today());
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [seededFor, setSeededFor] = useState<string | null>(null);

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const yearId = context.data?.academic_year?.id;

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const types = useQuery({
    queryKey: ["attendance", "types", "learner"],
    queryFn: () => attendanceService.listTypes({ page_size: 50 }),
  });

  const register = useQuery({
    queryKey: ["attendance", "register", classSection, date, yearId],
    queryFn: () =>
      attendanceService.register(yearId!, Number(classSection), date),
    enabled: Boolean(classSection) && Boolean(yearId) && Boolean(date),
  });

  // Seed the draft from whatever is already saved, so the grid opens showing the
  // real state rather than blank. Done during render (React's "adjusting state
  // when props change" pattern) rather than in an effect, so there is no extra
  // commit and no flash of empty selects. Re-seeds only when the class or date
  // changes — never on a refetch, which would discard unsaved edits.
  const seedKey = `${classSection}|${date}`;
  if (register.data && seededFor !== seedKey) {
    setSeededFor(seedKey);
    setDrafts(
      Object.fromEntries(
        register.data.map((row) => [
          row.enrolment,
          { attendance_type: row.attendance_type, remark: row.remark },
        ])
      )
    );
  }

  const save = useMutation({
    mutationFn: () => {
      const entries = Object.entries(drafts)
        .filter(([, draft]) => draft.attendance_type !== null)
        .map(([enrolment, draft]) => ({
          enrolment: Number(enrolment),
          attendance_type: draft.attendance_type as number,
          remark: draft.remark,
        }));
      return attendanceService.markRegister({
        academic_year: yearId!,
        class_section: Number(classSection),
        date,
        entries,
      });
    },
    onSuccess: (result) => {
      const parts = [`${result.created} added`, `${result.updated} updated`];
      if (result.newly_absent.length > 0) {
        parts.push(`${result.newly_absent.length} newly absent`);
      }
      toast.success(`Register saved — ${parts.join(", ")}.`);
      queryClient.invalidateQueries({ queryKey: ["attendance"] });
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not save the register."
      );
    },
  });

  const holiday = useMutation({
    mutationFn: () =>
      attendanceService.markHoliday({
        academic_year: yearId!,
        class_section: Number(classSection),
        date,
      }),
    onSuccess: () => {
      toast.success("Class marked as on holiday.");
      queryClient.invalidateQueries({ queryKey: ["attendance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not mark the holiday."
      ),
  });

  function setAll(typeId: number) {
    setDrafts((prev) => {
      const next: Record<number, Draft> = {};
      for (const [enrolment, draft] of Object.entries(prev)) {
        next[Number(enrolment)] = { ...draft, attendance_type: typeId };
      }
      return next;
    });
  }

  if (!context.isLoading && !yearId) {
    return (
      <EmptyState
        title="No current academic year"
        description="Set a current academic year under Settings → Academic before taking a register."
      />
    );
  }

  const learnerTypes =
    types.data?.results.filter(
      (t) => t.applies_to !== "staff" && t.is_active
    ) ?? [];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-2">
          <Label htmlFor="reg-class">Class</Label>
          <Select value={classSection} onValueChange={setClassSection}>
            <SelectTrigger id="reg-class" className="w-64">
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

        <div className="space-y-2">
          <Label htmlFor="reg-date">Date</Label>
          <Input
            id="reg-date"
            type="date"
            value={date}
            max={today()}
            onChange={(e) => setDate(e.target.value)}
            className="w-44"
          />
        </div>

        {canMark && classSection ? (
          <Button
            variant="outline"
            disabled={holiday.isPending}
            onClick={() => {
              if (window.confirm("Mark the whole class as on holiday for this date?")) {
                holiday.mutate();
              }
            }}
          >
            <CalendarOff className="size-4" aria-hidden /> Mark holiday
          </Button>
        ) : null}
      </div>

      {!classSection ? (
        <EmptyState
          title="Select a class"
          description="Choose a class and date to take the register."
        />
      ) : register.isLoading ? (
        <TableSkeleton rows={8} columns={4} />
      ) : register.isError ? (
        <ErrorState
          message="Could not load the register."
          onRetry={() => register.refetch()}
        />
      ) : (register.data?.length ?? 0) === 0 ? (
        <EmptyState
          title="No learners enrolled"
          description="This class has no active enrolments for the current year."
        />
      ) : (
        <>
          {canMark ? (
            <div className="flex flex-wrap items-center gap-2 rounded-md border bg-muted/40 p-2">
              <span className="text-sm text-muted-foreground">Mark all as</span>
              {learnerTypes.map((type) => (
                <Button
                  key={type.id}
                  size="sm"
                  variant="outline"
                  onClick={() => setAll(type.id)}
                >
                  {type.name}
                </Button>
              ))}
            </div>
          ) : null}

          <div className="overflow-x-auto rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-20">Roll</TableHead>
                  <TableHead>Learner</TableHead>
                  <TableHead className="w-56">Attendance</TableHead>
                  <TableHead>Remark</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {register.data?.map((row) => {
                  const draft = drafts[row.enrolment];
                  return (
                    <TableRow
                      key={row.enrolment}
                      className={cn(!row.marked && "bg-muted/30")}
                    >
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
                        <Select
                          value={
                            draft?.attendance_type
                              ? String(draft.attendance_type)
                              : ""
                          }
                          disabled={!canMark}
                          onValueChange={(v) =>
                            setDrafts((prev) => ({
                              ...prev,
                              [row.enrolment]: {
                                attendance_type: Number(v),
                                remark: prev[row.enrolment]?.remark ?? "",
                              },
                            }))
                          }
                        >
                          <SelectTrigger
                            aria-label={`Attendance for ${row.learner_name}`}
                          >
                            <SelectValue placeholder="Not marked" />
                          </SelectTrigger>
                          <SelectContent>
                            {learnerTypes.map((type) => (
                              <SelectItem key={type.id} value={String(type.id)}>
                                {type.name}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </TableCell>
                      <TableCell>
                        <Input
                          value={draft?.remark ?? ""}
                          disabled={!canMark}
                          placeholder="Optional"
                          aria-label={`Remark for ${row.learner_name}`}
                          onChange={(e) =>
                            setDrafts((prev) => ({
                              ...prev,
                              [row.enrolment]: {
                                attendance_type:
                                  prev[row.enrolment]?.attendance_type ?? null,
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

          {canMark ? (
            <div className="flex justify-end">
              <Button onClick={() => save.mutate()} disabled={save.isPending}>
                <Save className="size-4" aria-hidden />
                {save.isPending ? "Saving…" : "Save register"}
              </Button>
            </div>
          ) : null}
        </>
      )}
    </div>
  );
}
