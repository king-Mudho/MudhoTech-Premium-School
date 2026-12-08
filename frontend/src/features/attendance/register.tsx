"use client";

/**
 * The daily learner register.
 *
 * One tap per learner: each attendance type is a button, not a dropdown. A live
 * tally shows how many are marked, a filter jumps to the ones still missing,
 * and the save bar stays in view while scrolling a long class. Saving posts the
 * same entries as before — the server upserts, so saving twice never
 * duplicates marks.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarOff, CheckCheck, Save, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { attendanceService } from "@/services/attendance";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";
import { cn } from "@/lib/utils";
import type { AttendanceCode, AttendanceType, RegisterRow } from "@/types/attendance";

/** Local edit state for one row before it is saved. */
interface Draft {
  attendance_type: number | null;
  remark: string;
}

type Filter = "all" | "unmarked" | "absent";

const today = () => new Date().toISOString().slice(0, 10);

/** Colours per type code. Selected fills all meet WCAG AA with white text. */
const TONE: Record<string, { on: string; dot: string }> = {
  present: { on: "bg-emerald-700 border-emerald-700 text-white", dot: "bg-emerald-600" },
  absent: { on: "bg-rose-600 border-rose-600 text-white", dot: "bg-rose-500" },
  late: { on: "bg-amber-700 border-amber-700 text-white", dot: "bg-amber-500" },
  late_excused: { on: "bg-indigo-600 border-indigo-600 text-white", dot: "bg-indigo-500" },
  half_day: { on: "bg-sky-700 border-sky-700 text-white", dot: "bg-sky-500" },
  holiday: { on: "bg-slate-600 border-slate-600 text-white", dot: "bg-slate-400" },
};
const toneFor = (code?: string) => TONE[code ?? ""] ?? { on: "bg-primary border-primary text-primary-foreground", dot: "bg-primary" };

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
}

export function AttendanceRegister() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canMark = can("attendance.learner", "add");

  const [classSection, setClassSection] = useState<string>("");
  const [date, setDate] = useState<string>(today());
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [seededFor, setSeededFor] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<Filter>("all");

  const context = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext });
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
    queryFn: () => attendanceService.register(yearId!, Number(classSection), date),
    enabled: Boolean(classSection) && Boolean(yearId) && Boolean(date),
  });

  // Seed the draft from whatever is already saved, so the grid opens showing the
  // real state rather than blank. Done during render (React's "adjusting state
  // when props change" pattern) rather than in an effect. Re-seeds only when the
  // class or date changes — never on a refetch, which would discard unsaved edits.
  const seedKey = `${classSection}|${date}`;
  if (register.data && seededFor !== seedKey) {
    setSeededFor(seedKey);
    setDrafts(
      Object.fromEntries(register.data.map((row) => [row.enrolment, { attendance_type: row.attendance_type, remark: row.remark }]))
    );
  }

  /** Every active learner type, in the school's order. */
  const learnerTypes = useMemo(
    () =>
      (types.data?.results ?? [])
        .filter((t) => t.applies_to !== "staff" && t.is_active)
        .sort((a, b) => a.sequence - b.sequence),
    [types.data]
  );
  /** Holiday is a whole-class action, so rows only offer the other types. */
  const rowTypes = learnerTypes.filter((t) => t.code !== "holiday");
  const typeById = useMemo(() => new Map(learnerTypes.map((t) => [t.id, t])), [learnerTypes]);
  const presentType = learnerTypes.find((t) => t.code === "present");

  const rows = register.data ?? [];
  const codeOf = (row: RegisterRow): AttendanceCode | undefined => {
    const id = drafts[row.enrolment]?.attendance_type;
    return id ? typeById.get(id)?.code : undefined;
  };
  const isAbsent = (row: RegisterRow) => {
    const id = drafts[row.enrolment]?.attendance_type;
    return id ? Boolean(typeById.get(id)?.counts_as_absence) : false;
  };

  const counts = learnerTypes
    .map((t) => ({ type: t, count: rows.filter((r) => drafts[r.enrolment]?.attendance_type === t.id).length }))
    .filter((c) => c.count > 0 || c.type.code !== "holiday");
  const marked = rows.filter((r) => drafts[r.enrolment]?.attendance_type).length;
  const unmarked = rows.length - marked;
  const absent = rows.filter(isAbsent).length;
  const dirty = rows.some((r) => {
    const d = drafts[r.enrolment];
    return d && (d.attendance_type !== r.attendance_type || d.remark !== r.remark);
  });

  const q = search.trim().toLowerCase();
  const visible = rows.filter((r) => {
    if (q && !`${r.learner_name} ${r.admission_no}`.toLowerCase().includes(q)) return false;
    if (filter === "unmarked") return !drafts[r.enrolment]?.attendance_type;
    if (filter === "absent") return isAbsent(r);
    return true;
  });

  const save = useMutation({
    mutationFn: () => {
      const entries = Object.entries(drafts)
        .filter(([, draft]) => draft.attendance_type !== null)
        .map(([enrolment, draft]) => ({
          enrolment: Number(enrolment),
          attendance_type: draft.attendance_type as number,
          remark: draft.remark,
        }));
      return attendanceService.markRegister({ academic_year: yearId!, class_section: Number(classSection), date, entries });
    },
    onSuccess: (result) => {
      const parts = [`${result.created} added`, `${result.updated} updated`];
      if (result.newly_absent.length > 0) parts.push(`${result.newly_absent.length} newly absent`);
      toast.success(`Register saved — ${parts.join(", ")}.`);
      // Re-seed only once the fresh copy has arrived; re-seeding from the stale
      // cache would blank the marks that were just saved.
      void queryClient.invalidateQueries({ queryKey: ["attendance"] }).then(() => setSeededFor(null));
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not save the register."),
  });

  const holiday = useMutation({
    mutationFn: () => attendanceService.markHoliday({ academic_year: yearId!, class_section: Number(classSection), date }),
    onSuccess: () => {
      toast.success("Class marked as on holiday.");
      void queryClient.invalidateQueries({ queryKey: ["attendance"] }).then(() => setSeededFor(null));
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not mark the holiday."),
  });

  function setType(enrolment: number, typeId: number) {
    setDrafts((prev) => ({ ...prev, [enrolment]: { attendance_type: typeId, remark: prev[enrolment]?.remark ?? "" } }));
  }

  function setRemark(enrolment: number, remark: string) {
    setDrafts((prev) => ({ ...prev, [enrolment]: { attendance_type: prev[enrolment]?.attendance_type ?? null, remark } }));
  }

  /** Fills only learners with no mark yet — never overwrites an absence already recorded. */
  function markRemainingPresent() {
    if (!presentType) return;
    setDrafts((prev) => {
      const next = { ...prev };
      for (const row of rows) {
        if (!next[row.enrolment]?.attendance_type) {
          next[row.enrolment] = { attendance_type: presentType.id, remark: next[row.enrolment]?.remark ?? "" };
        }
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

  const classLabel = classSections.data?.results.find((cs) => String(cs.id) === classSection)?.label;

  return (
    <div className="space-y-4">
      {/* ------------------------------------------------ class and date */}
      <div className="flex flex-wrap items-end gap-3">
        <div className="space-y-1.5">
          <Label htmlFor="reg-class">Class</Label>
          <Select value={classSection} onValueChange={setClassSection}>
            <SelectTrigger id="reg-class" className="w-56 bg-card">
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
        <div className="space-y-1.5">
          <Label htmlFor="reg-date">Date</Label>
          <Input id="reg-date" type="date" value={date} max={today()} onChange={(e) => setDate(e.target.value)} className="w-44 bg-card" />
        </div>
        {canMark && classSection ? (
          <Button
            variant="outline"
            className="bg-card"
            disabled={holiday.isPending}
            onClick={() => {
              if (window.confirm("Mark the whole class as on holiday for this date?")) holiday.mutate();
            }}
          >
            <CalendarOff className="size-4" aria-hidden /> Mark as holiday
          </Button>
        ) : null}
      </div>

      {!classSection ? (
        <div className="rounded-2xl border bg-card">
          <EmptyState title="Select a class" description="Choose a class and date to take the register." />
        </div>
      ) : register.isLoading || types.isLoading ? (
        <div className="rounded-2xl border bg-card p-4">
          <TableSkeleton rows={8} columns={3} />
        </div>
      ) : register.error instanceof ApiError && register.error.code === "not_your_class" ? (
        // BR-ATT-008: retrying cannot help; say why instead.
        <div className="rounded-2xl border bg-card">
          <EmptyState title="Not your class" description={register.error.message} />
        </div>
      ) : register.isError ? (
        <ErrorState message="Could not load the register." onRetry={() => register.refetch()} />
      ) : rows.length === 0 ? (
        <div className="rounded-2xl border bg-card">
          <EmptyState title="No learners enrolled" description="This class has no active enrolments for the current year." />
        </div>
      ) : (
        <>
          {/* ------------------------------------------------ tally */}
          <section aria-label="Register tally" className="rounded-2xl border bg-card p-4 sm:p-5">
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
              {counts.map(({ type, count }) => (
                <span key={type.id} className="inline-flex items-center gap-2">
                  <span className={cn("size-2.5 rounded-full", toneFor(type.code).dot)} aria-hidden />
                  <span className="text-lg font-semibold tabular-nums">{count}</span>
                  <span className="text-sm text-muted-foreground">{type.name}</span>
                </span>
              ))}
              <span className="inline-flex items-center gap-2">
                <span className="size-2.5 rounded-full bg-muted-foreground/40" aria-hidden />
                <span className="text-lg font-semibold tabular-nums">{unmarked}</span>
                <span className="text-sm text-muted-foreground">Not marked</span>
              </span>
              <span className="ms-auto text-sm font-semibold">
                {marked} of {rows.length} marked
              </span>
            </div>
            <div className="mt-3 flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-muted" aria-hidden>
              {counts.map(({ type, count }) =>
                count ? <div key={type.id} className={cn("h-full transition-[flex-grow]", toneFor(type.code).dot)} style={{ flexGrow: count }} /> : null
              )}
              {unmarked ? <div className="h-full bg-muted" style={{ flexGrow: unmarked }} /> : null}
            </div>
          </section>

          {/* ------------------------------------------------ toolbar */}
          <div className="flex flex-wrap items-center gap-2">
            {canMark && presentType ? (
              <Button variant="secondary" onClick={markRemainingPresent} disabled={unmarked === 0}>
                <CheckCheck className="size-4" aria-hidden /> Mark remaining present
              </Button>
            ) : null}
            <div className="relative w-full sm:w-72">
              <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search learners in this class"
                aria-label="Search learners in this class"
                className="bg-card ps-9"
              />
            </div>
            <div role="tablist" aria-label="Show" className="ms-auto inline-flex overflow-hidden rounded-lg border bg-card text-sm">
              {(
                [
                  ["all", `All ${rows.length}`],
                  ["unmarked", `Not marked ${unmarked}`],
                  ["absent", `Absent ${absent}`],
                ] as [Filter, string][]
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  role="tab"
                  aria-selected={filter === key}
                  onClick={() => setFilter(key)}
                  className={cn(
                    "px-3 py-1.5 font-medium transition-colors",
                    filter === key ? "bg-primary/10 text-primary" : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* ------------------------------------------------ rows */}
          <div className="overflow-hidden rounded-2xl border bg-card">
            <div className="hidden grid-cols-[minmax(0,1.1fr)_auto_minmax(0,1fr)] gap-4 border-b bg-muted/60 px-5 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground md:grid">
              <span>Learner</span>
              <span>Status ({rowTypes.map((t) => t.short_code).join(" · ")})</span>
              <span>Remark</span>
            </div>
            {visible.length === 0 ? (
              <p className="px-5 py-10 text-center text-sm text-muted-foreground">
                {filter === "unmarked" ? "Everyone is marked." : filter === "absent" ? "No one is absent." : `No learner matches “${search}”.`}
              </p>
            ) : (
              <ul>
                {visible.map((row) => {
                  const draft = drafts[row.enrolment];
                  const selected = draft?.attendance_type ?? null;
                  const code = codeOf(row);
                  const isHoliday = code === "holiday";
                  return (
                    <li
                      key={row.enrolment}
                      className={cn(
                        "grid gap-3 border-b px-4 py-3 last:border-b-0 md:grid-cols-[minmax(0,1.1fr)_auto_minmax(0,1fr)] md:items-center md:gap-4 md:px-5",
                        !selected && "bg-amber-50 dark:bg-amber-950/20"
                      )}
                    >
                      <div className="flex min-w-0 items-center gap-3">
                        <span className="grid size-9 shrink-0 place-items-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                          {initials(row.learner_name)}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{row.learner_name}</span>
                          <span className="block text-xs tabular-nums text-muted-foreground">
                            {row.admission_no}
                            {row.roll_no ? ` · Roll ${row.roll_no}` : ""}
                          </span>
                        </span>
                      </div>

                      <div role="radiogroup" aria-label={`Attendance for ${row.learner_name}`} className="flex gap-1.5">
                        {rowTypes.map((t: AttendanceType) => {
                          const on = selected === t.id;
                          return (
                            <button
                              key={t.id}
                              type="button"
                              role="radio"
                              aria-checked={on}
                              aria-label={t.name}
                              title={t.name}
                              disabled={!canMark}
                              onClick={() => setType(row.enrolment, t.id)}
                              className={cn(
                                "h-10 flex-1 rounded-lg border text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-60 md:h-9 md:w-10 md:flex-none",
                                on ? toneFor(t.code).on : "border-border bg-card text-muted-foreground hover:bg-muted hover:text-foreground"
                              )}
                            >
                              {t.short_code || t.name.charAt(0)}
                            </button>
                          );
                        })}
                        {isHoliday ? (
                          <span className={cn("grid h-10 place-items-center rounded-lg px-2.5 text-xs font-semibold md:h-9", toneFor("holiday").on)}>Holiday</span>
                        ) : null}
                      </div>

                      <Input
                        value={draft?.remark ?? ""}
                        disabled={!canMark}
                        placeholder={isAbsent(row) ? "Reason for absence" : "Optional note"}
                        aria-label={`Remark for ${row.learner_name}`}
                        onChange={(e) => setRemark(row.enrolment, e.target.value)}
                      />
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          {/* ------------------------------------------------ save bar */}
          {canMark ? (
            <div className="sticky bottom-3 z-10 flex flex-wrap items-center gap-3 rounded-2xl bg-[#0b2344] px-4 py-3 text-white shadow-lg sm:px-5">
              <span className={cn("size-2.5 rounded-full", unmarked ? "bg-amber-400" : "bg-emerald-400")} aria-hidden />
              <span className="text-sm font-medium" aria-live="polite">
                {unmarked ? `${unmarked} ${unmarked === 1 ? "learner" : "learners"} not marked yet` : `Everyone in ${classLabel ?? "the class"} is marked`}
              </span>
              {dirty ? <span className="text-xs text-sky-200">· Unsaved changes</span> : null}
              <Button onClick={() => save.mutate()} disabled={save.isPending || marked === 0} className="ms-auto">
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
