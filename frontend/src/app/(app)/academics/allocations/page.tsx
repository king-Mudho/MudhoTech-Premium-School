"use client";

/**
 * Teaching allocations — who teaches what, and who runs each class.
 *
 * ★ Legacy's `teacher_subjects` was session-scoped but `class_teacher` was not,
 * so a form-teacher assignment silently carried into every future year while
 * subject allocations did not. Both are year-scoped here. The timetable hangs
 * off a subject allocation, so a slot can never exist without a teacher,
 * subject and class behind it.
 */

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, UserCog } from "lucide-react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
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
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";
import { staffService } from "@/services/staff";

function apiMessage(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

function AllocateSubjectDialog({
  year,
  classSection,
  teachers,
}: {
  year: number;
  classSection: number;
  teachers: { user: number; full_name: string }[];
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [subject, setSubject] = useState("");
  const [teacher, setTeacher] = useState("");

  const subjects = useQuery({
    queryKey: ["academics", "subjects"],
    queryFn: () => academicsService.listSubjects({ page_size: 200 }),
    enabled: open,
  });

  const create = useMutation({
    mutationFn: () =>
      academicsService.createAllocation({
        academic_year: year,
        class_section: classSection,
        subject: Number(subject),
        teacher: Number(teacher),
      }),
    onSuccess: () => {
      toast.success("Subject allocated.");
      void queryClient.invalidateQueries({ queryKey: ["academics", "allocations"] });
      setOpen(false);
      setSubject("");
      setTeacher("");
    },
    onError: (error) =>
      toast.error(apiMessage(error, "Could not allocate the subject.")),
  });

  const canSubmit = Boolean(subject) && Boolean(teacher);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="size-4" aria-hidden /> Allocate subject
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Allocate a subject</DialogTitle>
          <DialogDescription>
            One teacher per subject for this class and year.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="al-subject">Subject</Label>
            <Select value={subject} onValueChange={setSubject}>
              <SelectTrigger id="al-subject">
                <SelectValue placeholder="Select a subject" />
              </SelectTrigger>
              <SelectContent>
                {subjects.data?.results.map((s) => (
                  <SelectItem key={s.id} value={String(s.id)}>
                    {s.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="al-teacher">Teacher</Label>
            <Select value={teacher} onValueChange={setTeacher}>
              <SelectTrigger id="al-teacher">
                <SelectValue placeholder="Select a teacher" />
              </SelectTrigger>
              <SelectContent>
                {teachers.map((t) => (
                  <SelectItem key={t.user} value={String(t.user)}>
                    {t.full_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Allocating…" : "Allocate"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function AssignClassTeacherDialog({
  year,
  classSection,
  teachers,
  hasPrimary,
}: {
  year: number;
  classSection: number;
  teachers: { user: number; full_name: string }[];
  hasPrimary: boolean;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [teacher, setTeacher] = useState("");
  const [isPrimary, setIsPrimary] = useState(!hasPrimary);

  const create = useMutation({
    mutationFn: () =>
      academicsService.createClassTeacher({
        academic_year: year,
        class_section: classSection,
        teacher: Number(teacher),
        is_primary: isPrimary,
      }),
    onSuccess: () => {
      toast.success("Class teacher assigned.");
      void queryClient.invalidateQueries({ queryKey: ["academics", "class-teachers"] });
      setOpen(false);
      setTeacher("");
    },
    onError: (error) =>
      toast.error(apiMessage(error, "Could not assign the class teacher.")),
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          <UserCog className="size-4" aria-hidden /> Assign teacher
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Assign a class teacher</DialogTitle>
          <DialogDescription>
            The form teacher for this class this year. Assistants can be added
            alongside the lead.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="ct-teacher">Teacher</Label>
            <Select value={teacher} onValueChange={setTeacher}>
              <SelectTrigger id="ct-teacher">
                <SelectValue placeholder="Select a teacher" />
              </SelectTrigger>
              <SelectContent>
                {teachers.map((t) => (
                  <SelectItem key={t.user} value={String(t.user)}>
                    {t.full_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={isPrimary}
              onChange={(event) => setIsPrimary(event.target.checked)}
              className="size-4"
            />
            Lead class teacher (rather than an assistant)
          </label>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            disabled={!teacher || create.isPending}
            onClick={() => create.mutate()}
          >
            {create.isPending ? "Assigning…" : "Assign"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function AllocationsPage() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canAllocate = can("academics.subject_allocation", "add");
  const canDeleteAllocation = can("academics.subject_allocation", "delete");
  const canAssignTeacher = can("academics.class_teacher", "add");
  const canDeleteTeacher = can("academics.class_teacher", "delete");

  const [year, setYear] = useState("");
  const [classSection, setClassSection] = useState("");

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 100 }),
  });
  const sections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });
  const staff = useQuery({
    queryKey: ["staff", "list", "active"],
    queryFn: () => staffService.list({ page_size: 300, is_active: true }),
  });

  const currentYearId = useMemo(
    () => years.data?.results.find((y) => y.is_current)?.id,
    [years.data]
  );
  const effectiveYear = year || (currentYearId ? String(currentYearId) : "");

  const teachers = useMemo(
    () =>
      (staff.data?.results ?? [])
        .filter((s): s is typeof s & { user: number } => s.user != null)
        .map((s) => ({ user: s.user, full_name: s.full_name })),
    [staff.data]
  );

  const allocations = useQuery({
    queryKey: ["academics", "allocations", effectiveYear, classSection],
    queryFn: () =>
      academicsService.listAllocations({
        academic_year: Number(effectiveYear),
        class_section: Number(classSection),
        page_size: 100,
      }),
    enabled: Boolean(effectiveYear) && Boolean(classSection),
  });

  const classTeachers = useQuery({
    queryKey: ["academics", "class-teachers", effectiveYear, classSection],
    queryFn: () =>
      academicsService.listClassTeachers({
        academic_year: Number(effectiveYear),
        class_section: Number(classSection),
        page_size: 20,
      }),
    enabled: Boolean(effectiveYear) && Boolean(classSection),
  });

  const removeAllocation = useMutation({
    mutationFn: (id: number) => academicsService.deleteAllocation(id),
    onSuccess: () => {
      toast.success("Allocation removed.");
      void queryClient.invalidateQueries({ queryKey: ["academics", "allocations"] });
    },
    onError: (error) => toast.error(apiMessage(error, "Could not remove it.")),
  });

  const removeClassTeacher = useMutation({
    mutationFn: (id: number) => academicsService.deleteClassTeacher(id),
    onSuccess: () => {
      toast.success("Class teacher removed.");
      void queryClient.invalidateQueries({ queryKey: ["academics", "class-teachers"] });
    },
    onError: (error) => toast.error(apiMessage(error, "Could not remove it.")),
  });

  const allocationRows = allocations.data?.results ?? [];
  const teacherRows = classTeachers.data?.results ?? [];
  const chosen = Boolean(effectiveYear) && Boolean(classSection);

  return (
    <>
      <PageHeader
        title="Teaching Allocations"
        description="Who teaches which subject to which class, and who runs each class — per academic year."
        crumbs={[{ label: "Academics" }, { label: "Allocations" }]}
      />

      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-4 pt-6">
          <div className="space-y-2">
            <Label htmlFor="al-year">Academic year</Label>
            <Select value={effectiveYear} onValueChange={setYear}>
              <SelectTrigger id="al-year" className="w-48">
                <SelectValue placeholder="Select a year" />
              </SelectTrigger>
              <SelectContent>
                {years.data?.results.map((y) => (
                  <SelectItem key={y.id} value={String(y.id)}>
                    {y.name}
                    {y.is_current ? " (current)" : ""}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="al-class">Class</Label>
            <Select value={classSection} onValueChange={setClassSection}>
              <SelectTrigger id="al-class" className="w-56">
                <SelectValue placeholder="Select a class" />
              </SelectTrigger>
              <SelectContent>
                {sections.data?.results
                  .filter((s) => s.is_active)
                  .map((s) => (
                    <SelectItem key={s.id} value={String(s.id)}>
                      {s.label}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      {!chosen ? (
        <EmptyState
          title="Pick a year and a class"
          description="Allocations are always scoped to one class in one academic year."
        />
      ) : (
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0">
              <CardTitle className="text-base">Class teacher</CardTitle>
              {canAssignTeacher && teachers.length > 0 ? (
                <AssignClassTeacherDialog
                  year={Number(effectiveYear)}
                  classSection={Number(classSection)}
                  teachers={teachers}
                  hasPrimary={teacherRows.some((t) => t.is_primary)}
                />
              ) : null}
            </CardHeader>
            <CardContent>
              {classTeachers.isLoading ? (
                <TableSkeleton rows={1} columns={2} />
              ) : teacherRows.length === 0 ? (
                <EmptyState
                  title="No class teacher"
                  description="Assign the form teacher for this class."
                />
              ) : (
                <ul className="space-y-2">
                  {teacherRows.map((row) => (
                    <li
                      key={row.id}
                      className="flex items-center justify-between text-sm"
                    >
                      <span className="flex items-center gap-2">
                        <span className="font-medium">{row.teacher_name}</span>
                        {row.is_primary ? (
                          <Badge>Lead</Badge>
                        ) : (
                          <Badge variant="secondary">Assistant</Badge>
                        )}
                      </span>
                      {canDeleteTeacher ? (
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          disabled={removeClassTeacher.isPending}
                          onClick={() => removeClassTeacher.mutate(row.id)}
                        >
                          <Trash2 className="size-4" aria-hidden />
                          <span className="sr-only">Remove {row.teacher_name}</span>
                        </Button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0">
              <CardTitle className="text-base">Subject allocations</CardTitle>
              {canAllocate && teachers.length > 0 ? (
                <AllocateSubjectDialog
                  year={Number(effectiveYear)}
                  classSection={Number(classSection)}
                  teachers={teachers}
                />
              ) : null}
            </CardHeader>
            <CardContent>
              {allocations.isLoading ? (
                <TableSkeleton rows={5} columns={3} />
              ) : allocations.isError ? (
                <ErrorState
                  message="Could not load allocations."
                  onRetry={() => allocations.refetch()}
                />
              ) : allocationRows.length === 0 ? (
                <EmptyState
                  title="Nothing allocated"
                  description="Allocate each subject this class is taught to a teacher."
                />
              ) : (
                <div className="overflow-x-auto rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Subject</TableHead>
                        <TableHead>Teacher</TableHead>
                        {canDeleteAllocation ? (
                          <TableHead className="w-12" />
                        ) : null}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {allocationRows.map((row) => (
                        <TableRow key={row.id}>
                          <TableCell className="font-medium">
                            {row.subject_name}
                          </TableCell>
                          <TableCell>{row.teacher_name}</TableCell>
                          {canDeleteAllocation ? (
                            <TableCell className="text-end">
                              <Button
                                variant="ghost"
                                size="icon-sm"
                                disabled={removeAllocation.isPending}
                                onClick={() => removeAllocation.mutate(row.id)}
                              >
                                <Trash2 className="size-4" aria-hidden />
                                <span className="sr-only">
                                  Remove {row.subject_name}
                                </span>
                              </Button>
                            </TableCell>
                          ) : null}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
              {teachers.length === 0 && !staff.isLoading ? (
                <p className="mt-3 text-xs text-muted-foreground">
                  No staff with a login account yet. Onboard staff under Staff &
                  Payroll first.
                </p>
              ) : null}
            </CardContent>
          </Card>
        </div>
      )}
    </>
  );
}
