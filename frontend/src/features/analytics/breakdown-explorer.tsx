"use client";

/**
 * One measure at three levels: the whole school, each grade, and the classes
 * of one grade. Clicking a grade's bar drills into its classes; the breadcrumb
 * climbs back out. Beside the bars, the make-up of the whole (girls and boys,
 * marks by type, score bands, invoice status, incident types).
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronRight, Download, Layers } from "lucide-react";
import { useState } from "react";

import {
  BarList,
  ChartEmpty,
  ORDINAL_COLORS,
  SERIES_COLORS,
  SegmentedBar,
  StackedColumns,
  formatValue,
} from "@/components/charts/charts";
import type { BarRow, Unit } from "@/components/charts/charts";
import { ErrorState } from "@/components/shared/states";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { analyticsService } from "@/services/analytics";
import type { Breakdown, BreakdownGroup, BreakdownLevel } from "@/types/analytics";

const LEVELS: { key: BreakdownLevel; label: string }[] = [
  { key: "school", label: "Whole school" },
  { key: "grade", label: "By grade" },
  { key: "class", label: "By class" },
];

const QUESTION: Record<string, string> = {
  enrolment: "How many learners are in each group",
  attendance: "Share of counted register marks that were present",
  results: "Mean percentage across recorded exam results",
  fees: "Billed this year less paid, per class of enrolment",
  discipline: "Incidents logged in the period, by the learner's class",
};

function num(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

function detailFor(data: Breakdown, row: BreakdownGroup): string {
  switch (data.measure) {
    case "enrolment":
      return `${row.female ?? 0} girls, ${row.male ?? 0} boys${Number(row.other) ? `, ${row.other} other` : ""}`;
    case "attendance":
      return `${row.days_present ?? 0} present of ${row.days_counted ?? 0} marks`;
    case "results":
      return `${row.results_counted ?? 0} results`;
    case "fees":
      return `billed ${formatValue(row.billed, "money")}, paid ${formatValue(row.paid, "money")}`;
    default:
      return "";
  }
}

export function BreakdownExplorer({ from, to }: { from: string; to: string }) {
  const [measure, setMeasure] = useState<string>("");
  const [level, setLevel] = useState<BreakdownLevel>("grade");
  const [grade, setGrade] = useState<number | null>(null);

  const options = useQuery({ queryKey: ["analytics", "breakdown-measures"], queryFn: analyticsService.breakdownMeasures });
  const measures = options.data?.measures ?? [];
  const grades = options.data?.grades ?? [];
  const selected = measures.find((m) => m.key === measure)?.key ?? measures[0]?.key ?? "";
  const classGrade = level === "class" ? grade ?? grades[0]?.id ?? null : null;
  const validRange = Boolean(from && to && from <= to);

  const params = { measure: selected, level, grade: classGrade, date_from: from, date_to: to };
  const data = useQuery({
    queryKey: ["analytics", "breakdown", params],
    queryFn: () => analyticsService.breakdown(params),
    enabled: Boolean(selected) && validRange && (level !== "class" || classGrade !== null),
    placeholderData: keepPreviousData,
  });

  if (options.isSuccess && measures.length === 0) return null;

  const result = data.data;
  const unit = (result?.unit ?? "count") as Unit;
  const rows: BarRow[] =
    result?.groups.map((g) => ({ id: g.id, label: g.label, value: num(g[result.headline]), detail: detailFor(result, g) })) ?? [];
  const drill = (row: BarRow) => {
    if (level === "grade" && typeof row.id === "number") {
      setGrade(row.id);
      setLevel("class");
    }
  };
  const school = result?.level === "school" ? result.groups[0] : null;

  return (
    <Card className="mt-8 border-border/80 shadow-sm">
      <CardHeader className="gap-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-primary">Drill down</p>
            <CardTitle className="mt-1 flex items-center gap-2 text-lg font-semibold">
              <Layers className="size-4 text-primary" aria-hidden /> Where it happens
            </CardTitle>
            <p className="mt-1 text-sm text-muted-foreground">
              {selected ? QUESTION[selected] : "Choose a measure"}. Select a grade to see its classes.
            </p>
          </div>
          {result ? (
            <a
              href={analyticsService.breakdownCsvUrl({ ...params, grade: classGrade ?? undefined })}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium text-primary hover:bg-primary/5"
            >
              <Download className="size-4" aria-hidden /> CSV
            </a>
          ) : null}
        </div>

        {/* Filters: one row, above the charts they scope. */}
        <div className="flex flex-wrap items-center gap-2">
          <div role="tablist" aria-label="Measure" className="flex flex-wrap gap-1 rounded-xl bg-muted/60 p-1">
            {measures.map((m) => (
              <button
                key={m.key}
                role="tab"
                type="button"
                aria-selected={m.key === selected}
                onClick={() => setMeasure(m.key)}
                className={cn(
                  "rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
                  m.key === selected ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground"
                )}
              >
                {m.label}
              </button>
            ))}
          </div>
          <div role="radiogroup" aria-label="Level" className="ml-auto flex gap-1 rounded-xl border p-1">
            {LEVELS.map((l) => (
              <button
                key={l.key}
                type="button"
                role="radio"
                aria-checked={level === l.key}
                onClick={() => setLevel(l.key)}
                className={cn(
                  "rounded-lg px-2.5 py-1 text-xs font-medium transition-colors",
                  level === l.key ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
                )}
              >
                {l.label}
              </button>
            ))}
          </div>
          {level === "class" && grades.length ? (
            <Select value={String(classGrade ?? "")} onValueChange={(v) => setGrade(Number(v))}>
              <SelectTrigger aria-label="Grade" className="h-9 w-40">
                <SelectValue placeholder="Grade" />
              </SelectTrigger>
              <SelectContent>
                {grades.map((g) => (
                  <SelectItem key={g.id} value={String(g.id)}>{g.label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          ) : null}
        </div>

        <nav aria-label="Level" className="flex items-center gap-1 text-xs text-muted-foreground">
          <button type="button" className="hover:text-foreground hover:underline" onClick={() => setLevel("school")}>School</button>
          {level !== "school" ? (
            <>
              <ChevronRight className="size-3" aria-hidden />
              <button type="button" className="hover:text-foreground hover:underline" onClick={() => setLevel("grade")}>Grades</button>
            </>
          ) : null}
          {level === "class" && result?.grade_label ? (
            <>
              <ChevronRight className="size-3" aria-hidden />
              <span className="font-medium text-foreground">{result.grade_label}</span>
            </>
          ) : null}
        </nav>
      </CardHeader>

      <CardContent>
        {!validRange ? (
          <ChartEmpty>Choose a valid date range to see the breakdown.</ChartEmpty>
        ) : options.isLoading || (data.isLoading && !result) ? (
          <p role="status" className="py-16 text-center text-sm text-muted-foreground">Loading breakdown…</p>
        ) : options.isError || data.isError ? (
          <ErrorState message="Could not load the breakdown." onRetry={() => data.refetch()} />
        ) : result ? (
          <div className={cn("grid gap-8 transition-opacity lg:grid-cols-5", data.isFetching && "opacity-60")}>
            <section className="lg:col-span-3" aria-label={`${result.label}, ${LEVELS.find((l) => l.key === result.level)?.label}`}>
              <h3 className="mb-3 text-sm font-semibold">
                {result.label}
                <span className="font-normal text-muted-foreground"> · {result.academic_year}</span>
              </h3>
              {school ? (
                <div className="rounded-xl bg-muted/40 p-6">
                  <p className="text-5xl font-semibold tracking-tight">{formatValue(school[result.headline], unit)}</p>
                  <p className="mt-2 text-sm text-muted-foreground">{detailFor(result, school) || result.label}</p>
                </div>
              ) : rows.length === 0 ? (
                <ChartEmpty>{level === "class" ? "This grade has no active classes." : "No grades are set up yet."}</ChartEmpty>
              ) : (
                <BarList
                  rows={rows}
                  unit={unit}
                  title={`${result.label} by ${level === "grade" ? "grade" : "class"}`}
                  onSelect={level === "grade" ? drill : undefined}
                  selectHint="Show its classes"
                />
              )}
              {result.measure === "enrolment" && !school && rows.length > 0 ? (
                <div className="mt-6">
                  <h4 className="mb-2 text-sm font-semibold">Girls and boys</h4>
                  <StackedColumns
                    title={`Girls and boys by ${level === "grade" ? "grade" : "class"}`}
                    parts={[
                      { key: "female", label: "Girls", color: SERIES_COLORS[0] },
                      { key: "male", label: "Boys", color: SERIES_COLORS[1] },
                      ...(result.groups.some((g) => Number(g.other)) ? [{ key: "other", label: "Other", color: SERIES_COLORS[2] }] : []),
                    ]}
                    groups={result.groups.map((g) => ({
                      label: g.label,
                      values: { female: Number(g.female ?? 0), male: Number(g.male ?? 0), other: Number(g.other ?? 0) },
                    }))}
                  />
                </div>
              ) : null}
            </section>
            <section className="lg:col-span-2" aria-label={result.composition_label}>
              <h3 className="mb-3 text-sm font-semibold">{result.composition_label}</h3>
              <SegmentedBar
                title={result.composition_label}
                segments={result.composition}
                colors={result.measure === "results" ? ORDINAL_COLORS : SERIES_COLORS}
              />
              <p className="mt-4 text-xs leading-relaxed text-muted-foreground">
                {level === "school" ? "Across the whole school" : level === "grade" ? "Across every grade" : `Across ${result.grade_label}`}
                {", "}
                {result.date_from} to {result.date_to}.
              </p>
            </section>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
