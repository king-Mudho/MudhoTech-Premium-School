"use client";

/**
 * Add a paper to an exam — one class, one subject, one mark ceiling.
 *
 * `full_marks` is the ceiling every percentage is computed against on the
 * server. Legacy accepted a mark of 150/100 and every average built on it was
 * wrong; here a mark above the paper's total is refused.
 */

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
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
import { examinationsService } from "@/services/examinations";

export function CreatePaperDialog({ examId }: { examId: number }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [classSection, setClassSection] = useState("");
  const [subject, setSubject] = useState("");
  const [dateOfExam, setDateOfExam] = useState("");
  const [fullMarks, setFullMarks] = useState("100");
  const [passMarks, setPassMarks] = useState("50");
  const [room, setRoom] = useState("");

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
    enabled: open,
  });

  const subjects = useQuery({
    queryKey: ["academics", "subjects"],
    queryFn: () => academicsService.listSubjects({ page_size: 200 }),
    enabled: open,
  });

  const create = useMutation({
    mutationFn: () =>
      examinationsService.createPaper({
        exam: examId,
        class_section: Number(classSection),
        subject: Number(subject),
        date_of_exam: dateOfExam || null,
        full_marks: fullMarks,
        pass_marks: passMarks,
        room: room.trim(),
      }),
    onSuccess: () => {
      toast.success("Paper added. Enter its marks from the paper selector.");
      void queryClient.invalidateQueries({ queryKey: ["examinations"] });
      setOpen(false);
      setClassSection("");
      setSubject("");
      setDateOfExam("");
      setRoom("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the paper."
      );
    },
  });

  const passOk =
    /^\d+(\.\d+)?$/.test(passMarks) &&
    /^\d+(\.\d+)?$/.test(fullMarks) &&
    Number(passMarks) <= Number(fullMarks);
  const canSubmit = Boolean(classSection) && Boolean(subject) && passOk;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="size-4" aria-hidden /> Add paper
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a paper</DialogTitle>
          <DialogDescription>
            One class and one subject. Every mark is scored against the full
            marks below.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="paper-class">Class</Label>
              <Select value={classSection} onValueChange={setClassSection}>
                <SelectTrigger id="paper-class">
                  <SelectValue placeholder="Select" />
                </SelectTrigger>
                <SelectContent>
                  {classSections.data?.results
                    .filter((cs) => cs.is_active)
                    .map((cs) => (
                      <SelectItem key={cs.id} value={String(cs.id)}>
                        {cs.label}
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="paper-subject">Subject</Label>
              <Select value={subject} onValueChange={setSubject}>
                <SelectTrigger id="paper-subject">
                  <SelectValue placeholder="Select" />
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
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-2">
              <Label htmlFor="paper-date">Date</Label>
              <Input
                id="paper-date"
                type="date"
                value={dateOfExam}
                onChange={(event) => setDateOfExam(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="paper-full">Full marks</Label>
              <Input
                id="paper-full"
                inputMode="decimal"
                value={fullMarks}
                onChange={(event) => setFullMarks(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="paper-pass">Pass marks</Label>
              <Input
                id="paper-pass"
                inputMode="decimal"
                value={passMarks}
                onChange={(event) => setPassMarks(event.target.value)}
              />
            </div>
          </div>
          {!passOk ? (
            <p className="text-xs text-destructive">
              Pass marks must be a number no greater than full marks.
            </p>
          ) : null}

          <div className="space-y-2">
            <Label htmlFor="paper-room">Room (optional)</Label>
            <Input
              id="paper-room"
              value={room}
              onChange={(event) => setRoom(event.target.value)}
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Adding…" : "Add paper"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
