"use client";

/**
 * Create an exam for the current academic year.
 *
 * An exam is a container; papers are added to it per class and subject, and
 * nothing reaches a report card until the exam is *published* — entering a mark
 * and releasing it are two separate acts (legacy showed marks the moment a
 * teacher typed them).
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
import { ApiError } from "@/services/client";
import { examinationsService } from "@/services/examinations";
import { settingsService } from "@/services/settings";

export function CreateExamDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [term, setTerm] = useState("");
  const [note, setNote] = useState("");

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
    enabled: open,
  });

  const year = context.data?.academic_year ?? null;

  const create = useMutation({
    mutationFn: () =>
      examinationsService.createExam({
        academic_year: year?.id,
        term: term ? Number(term) : null,
        name: name.trim(),
        note: note.trim(),
      }),
    onSuccess: (exam) => {
      toast.success(`${exam.name} created. Add a paper per class and subject.`);
      void queryClient.invalidateQueries({ queryKey: ["examinations"] });
      setOpen(false);
      setName("");
      setTerm("");
      setNote("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not create the exam."
      );
    },
  });

  const canSubmit = name.trim().length > 0 && Boolean(year);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="size-4" aria-hidden /> Create exam
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create an exam</DialogTitle>
          <DialogDescription>
            {year
              ? `For ${year.name}. Publish it later to release report cards.`
              : "Set a current academic year first, under Settings."}
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="exam-name">Name</Label>
            <Input
              id="exam-name"
              placeholder="e.g. End of Term 1"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="exam-term">Term (optional)</Label>
            <Select value={term} onValueChange={setTerm}>
              <SelectTrigger id="exam-term">
                <SelectValue placeholder="No specific term" />
              </SelectTrigger>
              <SelectContent>
                {(year?.terms ?? []).map((t) => (
                  <SelectItem key={t.id} value={String(t.id)}>
                    {t.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label htmlFor="exam-note">Note (optional)</Label>
            <Input
              id="exam-note"
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Creating…" : "Create exam"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
