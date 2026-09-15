"use client";

/**
 * Enrol a learner into a class for an academic year.
 *
 * The enrolment row is the hinge of the schema — fees, marks and attendance all
 * attach to it, not to the learner. Legacy's `student_session` did the same job
 * with no foreign keys, so a class list could point at a deleted learner. Here
 * it is a real FK created deliberately from the learner's own page.
 */

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GraduationCap } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { academicsService } from "@/services/academics";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";

export function EnrolLearnerDialog({ learnerId }: { learnerId: number }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [year, setYear] = useState("");
  const [classSection, setClassSection] = useState("");
  const [rollNo, setRollNo] = useState("");

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 100 }),
    enabled: open,
  });

  const sections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
    enabled: open,
  });

  const currentYearId = useMemo(
    () => years.data?.results.find((y) => y.is_current)?.id,
    [years.data]
  );
  const effectiveYear = year || (currentYearId ? String(currentYearId) : "");

  const enrol = useMutation({
    mutationFn: () =>
      learnersService.enrol({
        learner: learnerId,
        academic_year: Number(effectiveYear),
        class_section: Number(classSection),
        roll_no: rollNo || undefined,
      }),
    onSuccess: (enrolment) => {
      toast.success(`Enrolled into ${enrolment.class_section_label}.`);
      void queryClient.invalidateQueries({ queryKey: ["learners"] });
      setOpen(false);
      setClassSection("");
      setRollNo("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not enrol the learner."
      );
    },
  });

  const sectionRows = sections.data?.results.filter((s) => s.is_active) ?? [];
  const canSubmit = Boolean(effectiveYear) && Boolean(classSection);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          <GraduationCap className="size-4" aria-hidden /> Enrol into class
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Enrol this learner</DialogTitle>
          <DialogDescription>
            One enrolment per academic year. Fees and marks attach to it.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="enrol-year">Academic year</Label>
            <Select value={effectiveYear} onValueChange={setYear}>
              <SelectTrigger id="enrol-year">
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
            <Label htmlFor="enrol-class">Class</Label>
            <Select value={classSection} onValueChange={setClassSection}>
              <SelectTrigger id="enrol-class">
                <SelectValue placeholder="Select a class" />
              </SelectTrigger>
              <SelectContent>
                {sectionRows.map((s) => (
                  <SelectItem key={s.id} value={String(s.id)}>
                    {s.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {sectionRows.length === 0 && !sections.isLoading ? (
              <p className="text-xs text-muted-foreground">
                No classes exist yet. Build the structure under Academics → Class
                Levels first.
              </p>
            ) : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="enrol-roll">Roll number (optional)</Label>
            <Input
              id="enrol-roll"
              className="w-32"
              value={rollNo}
              onChange={(event) => setRollNo(event.target.value)}
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || enrol.isPending} onClick={() => enrol.mutate()}>
            {enrol.isPending ? "Enrolling…" : "Enrol"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
