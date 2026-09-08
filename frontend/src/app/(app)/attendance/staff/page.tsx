"use client";

/**
 * The staff register.
 *
 * ★ Legacy had no staff attendance at all — `staff_attendance` and
 * `staff_attendance_type` exist in the schema and hold nothing in the live
 * database. So this is not a rebuild of anything; it is the register a school
 * needs to run payroll honestly, since unpaid leave is a deduction and a
 * deduction has to be evidenced.
 *
 * Marking is an upsert on (staff, date), so re-saving a day corrects it rather
 * than writing a second row — the defect BR-ATT-002 records on the learner side,
 * avoided here from the start.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarCheck, Save } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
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
import { ApiError } from "@/services/client";
import { attendanceService } from "@/services/attendance";
import { staffService } from "@/services/staff";

function today() {
  return new Date().toISOString().slice(0, 10);
}

export default function StaffAttendancePage() {
  const queryClient = useQueryClient();
  const [date, setDate] = useState(today);
  // Only what the user has *changed* lives in state. What is already saved is
  // derived from the query, so the two cannot drift apart and there is no
  // effect copying one into the other.
  const [edits, setEdits] = useState<Record<number, number>>({});

  const types = useQuery({
    queryKey: ["attendance", "types", "staff"],
    queryFn: () => attendanceService.listTypes({ page_size: 50 }),
  });
  const staff = useQuery({
    queryKey: ["staff", "list", "register"],
    queryFn: () => staffService.list({ page_size: 200, is_active: true }),
  });
  const existing = useQuery({
    queryKey: ["attendance", "staff-marks", date],
    queryFn: () =>
      attendanceService.listStaffMarks({ date, page_size: 200 }),
  });

  /** Types a staff register may use — `applies_to` is 'learner', 'staff' or 'both'. */
  const staffTypes = useMemo(
    () =>
      (types.data?.results ?? []).filter(
        (type) => type.applies_to !== "learner" && type.is_active
      ),
    [types.data]
  );

  /** What the register already holds for this day. */
  const saved = useMemo(() => {
    const map: Record<number, number> = {};
    for (const row of existing.data?.results ?? []) {
      map[row.staff] = row.attendance_type;
    }
    return map;
  }, [existing.data]);

  // An edit starts from the truth rather than from blank, and unedited people
  // keep whatever was saved.
  const marks = useMemo(() => ({ ...saved, ...edits }), [saved, edits]);

  const save = useMutation({
    mutationFn: () =>
      attendanceService.markStaffRegister({
        date,
        entries: Object.entries(marks).map(([staffId, typeId]) => ({
          staff: Number(staffId),
          attendance_type: typeId,
        })),
      }),
    onSuccess: (result) => {
      toast.success(
        `Register saved — ${result.created} new, ${result.updated} corrected.`
      );
      void queryClient.invalidateQueries({ queryKey: ["attendance"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not save the register."
      ),
  });

  const rows = staff.data?.results ?? [];
  const marked = Object.keys(marks).length;

  return (
    <>
      <PageHeader
        title="Staff Attendance"
        description="One mark per person per day. Re-saving a day corrects it."
        crumbs={[{ label: "Attendance" }, { label: "Staff" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="space-y-2">
              <Label htmlFor="staff-register-date">Date</Label>
              <Input
                id="staff-register-date"
                type="date"
                value={date}
                max={today()}
                onChange={(e) => {
                  setDate(e.target.value);
                  setEdits({});
                }}
                className="w-48"
              />
            </div>

            <PermissionGate module="attendance.staff" action="add">
              <Button
                disabled={save.isPending || marked === 0}
                onClick={() => save.mutate()}
              >
                <Save className="size-4" aria-hidden />
                Save register
              </Button>
            </PermissionGate>
          </div>

          {staff.isLoading || types.isLoading ? (
            <TableSkeleton rows={8} columns={3} />
          ) : staff.isError ? (
            <ErrorState message="Could not load staff." onRetry={() => staff.refetch()} />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No staff"
              description="Onboard a staff member before taking a register."
            />
          ) : staffTypes.length === 0 ? (
            <EmptyState
              title="No staff attendance types"
              description="Add an attendance type that applies to staff in Settings."
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Employee</TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead className="w-56">Mark</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((member) => (
                      <TableRow key={member.id}>
                        <TableCell className="tabular-figures">
                          {member.employee_id}
                        </TableCell>
                        <TableCell className="font-medium">
                          {member.full_name}
                        </TableCell>
                        <TableCell>
                          <Select
                            value={
                              marks[member.id] ? String(marks[member.id]) : undefined
                            }
                            onValueChange={(value) =>
                              setEdits((current) => ({
                                ...current,
                                [member.id]: Number(value),
                              }))
                            }
                          >
                            <SelectTrigger
                              className="w-52"
                              aria-label={`Mark for ${member.full_name}`}
                            >
                              <SelectValue placeholder="Not marked" />
                            </SelectTrigger>
                            <SelectContent>
                              {staffTypes.map((type) => (
                                <SelectItem key={type.id} value={String(type.id)}>
                                  {type.name}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <CalendarCheck className="size-4" aria-hidden />
                <span className="tabular-figures">
                  {marked} of {rows.length} marked for {date}.
                </span>
                Anyone left unmarked is saved as nothing at all, not as present.
              </p>
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}
