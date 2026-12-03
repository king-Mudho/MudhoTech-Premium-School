"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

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
import { homeworkService } from "@/services/homework";
import { settingsService } from "@/services/settings";

const schema = z.object({
  title: z.string().min(1, "A title is required"),
  description: z.string().optional(),
  due_on: z.string().min(1, "A due date is required"),
});

type FormValues = z.infer<typeof schema>;

export function AssignHomeworkDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [classSection, setClassSection] = useState("");
  const [subject, setSubject] = useState("");
  const [attachment, setAttachment] = useState<File | null>(null);

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const yearId = context.data?.academic_year?.id;

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  // Only subjects actually allocated to the chosen class this year can be set —
  // the backend enforces this, so the picker must reflect it.
  const allocations = useQuery({
    queryKey: ["academics", "allocations", classSection, yearId],
    queryFn: () =>
      academicsService.listAllocations({
        class_section: classSection,
        academic_year: yearId,
        page_size: 100,
      }),
    enabled: Boolean(classSection) && Boolean(yearId),
  });

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", description: "", due_on: "" },
  });

  const assign = useMutation({
    mutationFn: (values: FormValues) => {
      const payload = new FormData();
      payload.set("title", values.title);
      payload.set("description", values.description ?? "");
      payload.set("due_on", values.due_on);
      payload.set("academic_year", String(yearId));
      payload.set("class_section", classSection);
      payload.set("subject", subject);
      if (attachment) payload.set("attachment", attachment);
      return homeworkService.assign(payload);
    },
    onSuccess: (created) => {
      toast.success(`"${created.title}" set for ${created.class_section_label}.`);
      queryClient.invalidateQueries({ queryKey: ["homework"] });
      setOpen(false);
      setClassSection("");
      setSubject("");
      setAttachment(null);
      form.reset({ title: "", description: "", due_on: "" });
    },
    onError: (error) => {
      if (error instanceof ApiError) {
        if (error.isValidation && error.details) {
          for (const [field, messages] of Object.entries(error.details)) {
            if (field in form.getValues()) {
              form.setError(field as keyof FormValues, { message: messages[0] });
            } else {
              toast.error(messages[0]);
            }
          }
          return;
        }
        // 409 when the subject is not allocated to that class.
        toast.error(error.message);
        return;
      }
      toast.error("Could not set the homework.");
    },
  });

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="size-4" aria-hidden /> Set homework
        </Button>
      </DialogTrigger>
      <DialogContent>
        <form
          onSubmit={form.handleSubmit((values) => {
            if (!yearId) {
              toast.error("Set a current academic year before assigning homework.");
              return;
            }
            if (!classSection || !subject) {
              toast.error("Choose a class and subject.");
              return;
            }
            assign.mutate(values);
          })}
          noValidate
        >
          <DialogHeader>
            <DialogTitle>Set homework</DialogTitle>
            <DialogDescription>
              Only subjects allocated to the chosen class this year can be set.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 py-4">
            <div className="space-y-2">
              <Label htmlFor="hw-class">Class</Label>
              <Select
                value={classSection}
                onValueChange={(v) => {
                  setClassSection(v);
                  setSubject("");
                }}
              >
                <SelectTrigger id="hw-class">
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
              <Label htmlFor="hw-subject">Subject</Label>
              <Select
                value={subject}
                onValueChange={setSubject}
                disabled={!classSection}
              >
                <SelectTrigger id="hw-subject">
                  <SelectValue
                    placeholder={
                      classSection ? "Select a subject" : "Choose a class first"
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {allocations.data?.results.map((a) => (
                    <SelectItem key={a.subject} value={String(a.subject)}>
                      {a.subject_name} — {a.teacher_name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {classSection && allocations.data?.results.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No subjects allocated to this class yet.
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="hw-title">Title</Label>
              <Input id="hw-title" {...form.register("title")} />
              {form.formState.errors.title ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.title.message}
                </p>
              ) : null}
            </div>

            <div className="space-y-2">
              <Label htmlFor="hw-desc">Instructions</Label>
              <textarea
                id="hw-desc"
                rows={4}
                className="w-full rounded-md border bg-transparent px-3 py-2 text-sm"
                {...form.register("description")}
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="hw-due">Due date</Label>
              <Input id="hw-due" type="date" {...form.register("due_on")} />
              {form.formState.errors.due_on ? (
                <p className="text-sm text-destructive">
                  {form.formState.errors.due_on.message}
                </p>
              ) : null}
            </div>
            <div className="space-y-2">
              <Label htmlFor="hw-attachment">Attachment (optional)</Label>
              <Input id="hw-attachment" type="file" accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.csv,.rtf,.odt,.ods,.jpg,.jpeg,.png,.gif,.webp,.zip,.rar,.7z" onChange={(event) => setAttachment(event.target.files?.[0] ?? null)} />
              <p className="text-xs text-muted-foreground">Documents, images or archives up to 25 MB. One file per homework.</p>
            </div>
          </div>

          <DialogFooter>
            <Button type="submit" disabled={assign.isPending || !yearId}>
              {assign.isPending ? "Setting…" : "Set homework"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
