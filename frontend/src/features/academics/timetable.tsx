"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { academicsService } from "@/services/academics";
import { settingsService } from "@/services/settings";
import type { TimetableSlot } from "@/types/academics";

const DAYS = [
  { value: 1, label: "Mon" },
  { value: 2, label: "Tue" },
  { value: 3, label: "Wed" },
  { value: 4, label: "Thu" },
  { value: 5, label: "Fri" },
];

function SlotCard({ slot }: { slot: TimetableSlot }) {
  return (
    <div className="rounded-md border bg-card p-2 text-xs">
      <p className="font-medium">{slot.subject_name}</p>
      <p className="tabular-figures text-muted-foreground">
        {slot.start_time.slice(0, 5)}–{slot.end_time.slice(0, 5)}
      </p>
      <p className="text-muted-foreground">{slot.teacher_name}</p>
      {slot.room ? (
        <p className="text-muted-foreground">Room {slot.room}</p>
      ) : null}
    </div>
  );
}

export function TimetablePanel() {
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
                      daySlots.map((slot) => <SlotCard key={slot.id} slot={slot} />)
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
