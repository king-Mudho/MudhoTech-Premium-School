"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";
import type { TimetableSlot } from "@/types/academics";

const DAYS = [
  { value: 1, label: "Mon" },
  { value: 2, label: "Tue" },
  { value: 3, label: "Wed" },
  { value: 4, label: "Thu" },
  { value: 5, label: "Fri" },
];

function SlotCard({
  slot,
  onRemove,
  removing,
}: {
  slot: TimetableSlot;
  onRemove?: () => void;
  removing?: boolean;
}) {
  return (
    <div className="rounded-md border bg-card p-2 text-xs">
      <div className="flex items-start justify-between gap-1">
        <p className="font-medium">{slot.subject_name}</p>
        {onRemove ? (
          <button
            type="button"
            aria-label={`Remove ${slot.subject_name}`}
            className="text-muted-foreground hover:text-destructive disabled:opacity-50"
            disabled={removing}
            onClick={onRemove}
          >
            <Trash2 className="size-3.5" aria-hidden />
          </button>
        ) : null}
      </div>
      <p className="tabular-figures text-muted-foreground">
        {slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)}
      </p>
      <p className="text-muted-foreground">{slot.teacher_name}</p>
      {slot.room ? <p className="text-muted-foreground">Room {slot.room}</p> : null}
    </div>
  );
}

function AddLessonDialog({
  classSection,
  academicYear,
}: {
  classSection: number;
  academicYear: number;
}) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [allocation, setAllocation] = useState("");
  const [day, setDay] = useState("");
  const [start, setStart] = useState("08:00");
  const [end, setEnd] = useState("08:40");
  const [room, setRoom] = useState("");

  const allocations = useQuery({
    queryKey: ["academics", "allocations", String(academicYear), String(classSection)],
    queryFn: () =>
      academicsService.listAllocations({
        academic_year: academicYear,
        class_section: classSection,
        page_size: 100,
      }),
    enabled: open,
  });

  const create = useMutation({
    mutationFn: () =>
      academicsService.createTimetableSlot({
        allocation: Number(allocation),
        day_of_week: Number(day),
        start_time: start,
        end_time: end,
        room: room.trim(),
      }),
    onSuccess: () => {
      toast.success("Lesson added.");
      void queryClient.invalidateQueries({ queryKey: ["academics", "class-week"] });
      setOpen(false);
      setAllocation("");
      setDay("");
      setRoom("");
    },
    onError: (error) => {
      // The server rejects teacher, class and room clashes with a 409.
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the lesson."
      );
    },
  });

  const timeOk = end > start;
  const canSubmit = Boolean(allocation) && Boolean(day) && timeOk;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <Plus className="size-4" aria-hidden /> Add lesson
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a lesson</DialogTitle>
          <DialogDescription>
            A lesson is a subject allocation placed on the week. Teacher, class
            and room clashes are refused.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="tt-allocation">Subject &amp; teacher</Label>
            <Select value={allocation} onValueChange={setAllocation}>
              <SelectTrigger id="tt-allocation">
                <SelectValue placeholder="Select an allocation" />
              </SelectTrigger>
              <SelectContent>
                {allocations.data?.results.map((a) => (
                  <SelectItem key={a.id} value={String(a.id)}>
                    {a.subject_name} — {a.teacher_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {(allocations.data?.results.length ?? 0) === 0 && !allocations.isLoading ? (
              <p className="text-xs text-muted-foreground">
                No subject allocations for this class yet. Set them under
                Academics → Allocations first.
              </p>
            ) : null}
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div className="space-y-2">
              <Label htmlFor="tt-day">Day</Label>
              <Select value={day} onValueChange={setDay}>
                <SelectTrigger id="tt-day">
                  <SelectValue placeholder="Day" />
                </SelectTrigger>
                <SelectContent>
                  {DAYS.map((d) => (
                    <SelectItem key={d.value} value={String(d.value)}>
                      {d.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="tt-start">Start</Label>
              <Input
                id="tt-start"
                type="time"
                value={start}
                onChange={(event) => setStart(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="tt-end">End</Label>
              <Input
                id="tt-end"
                type="time"
                value={end}
                onChange={(event) => setEnd(event.target.value)}
              />
            </div>
          </div>
          {!timeOk ? (
            <p className="text-xs text-destructive">
              The end time must be after the start time.
            </p>
          ) : null}

          <div className="space-y-2">
            <Label htmlFor="tt-room">Room (optional)</Label>
            <Input
              id="tt-room"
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
            {create.isPending ? "Adding…" : "Add lesson"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function TimetablePanel() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const canEdit = can("academics.timetable", "change");
  const canDelete = can("academics.timetable", "delete");
  const [classSectionId, setClassSectionId] = useState<string>("");

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const yearId = context.data?.academic_year?.id;

  const slots = useQuery({
    queryKey: ["academics", "class-week", classSectionId, yearId],
    queryFn: () => academicsService.classWeek(Number(classSectionId), yearId!),
    enabled: Boolean(classSectionId) && Boolean(yearId),
  });

  const remove = useMutation({
    mutationFn: (id: number) => academicsService.deleteTimetableSlot(id),
    onSuccess: () => {
      toast.success("Lesson removed.");
      void queryClient.invalidateQueries({ queryKey: ["academics", "class-week"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not remove the lesson."
      ),
  });

  if (!context.isLoading && !yearId) {
    return (
      <EmptyState
        title="No current academic year"
        description="Set a current academic year under Settings → Academic before building a timetable."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-2">
          <Label htmlFor="tt-class-section">Class</Label>
          <Select value={classSectionId} onValueChange={setClassSectionId}>
            <SelectTrigger id="tt-class-section" className="w-64">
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
        {context.data?.academic_year ? (
          <p className="pb-2 text-sm text-muted-foreground">
            {context.data.academic_year.name}
            {context.data.academic_term ? ` · ${context.data.academic_term.name}` : ""}
          </p>
        ) : null}
        {classSectionId && yearId && canEdit ? (
          <div className="ms-auto pb-0.5">
            <AddLessonDialog
              classSection={Number(classSectionId)}
              academicYear={yearId}
            />
          </div>
        ) : null}
      </div>

      {!classSectionId ? (
        <EmptyState
          title="Select a class"
          description="Choose a class to see its weekly timetable."
        />
      ) : slots.isLoading ? (
        <LoadingState label="Loading timetable…" />
      ) : slots.isError ? (
        <ErrorState
          message="Could not load the timetable."
          onRetry={() => slots.refetch()}
        />
      ) : (slots.data?.length ?? 0) === 0 ? (
        <EmptyState
          title="No lessons scheduled"
          description="This class has no timetable slots for the current year yet."
        />
      ) : (
        <div className="overflow-x-auto">
          <div className="grid min-w-[720px] grid-cols-5 gap-3">
            {DAYS.map((day) => {
              const daySlots = (slots.data ?? [])
                .filter((s) => s.day_of_week === day.value)
                .sort((a, b) => a.start_time.localeCompare(b.start_time));

              return (
                <Card key={day.value}>
                  <CardContent className="space-y-2 p-3">
                    <p className="text-sm font-semibold">{day.label}</p>
                    {daySlots.length === 0 ? (
                      <p className="py-4 text-center text-xs text-muted-foreground">
                        No lessons
                      </p>
                    ) : (
                      daySlots.map((slot) => (
                        <SlotCard
                          key={slot.id}
                          slot={slot}
                          removing={remove.isPending}
                          onRemove={
                            canDelete ? () => remove.mutate(slot.id) : undefined
                          }
                        />
                      ))
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
