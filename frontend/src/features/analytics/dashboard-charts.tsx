"use client";

/**
 * The dashboard's chart row: the last twelve months of fees and attendance,
 * and this year's learners by grade. Each chart appears only when the viewer
 * may see its module; nothing here computes a figure of its own.
 */

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import type { ReactNode } from "react";

import { BarList, ChartEmpty, SERIES_COLORS, SegmentedBar, TrendChart } from "@/components/charts/charts";
import type { TrendSeries } from "@/components/charts/charts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { analyticsService } from "@/services/analytics";
import type { Trend } from "@/types/analytics";

function isoDate(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** The twelve months ending with this one. */
function lastTwelveMonths() {
  const today = new Date();
  const start = new Date(today.getFullYear(), today.getMonth() - 11, 1);
  return { date_from: isoDate(start), date_to: isoDate(today) };
}

const MONTH = new Intl.DateTimeFormat(undefined, { month: "short" });

function toPoints(trend: Trend | undefined, measures: string[]) {
  return (trend?.points ?? []).map((p) => {
    const [y, m] = p.month.split("-").map(Number);
    const values: Record<string, number | null> = {};
    for (const key of measures) {
      const raw = p[key];
      const n = raw === null || raw === undefined || raw === "" ? null : Number(raw);
      values[key] = n !== null && Number.isFinite(n) ? n : null;
    }
    return { label: MONTH.format(new Date(y, m - 1, 1)), values };
  });
}

function ChartCard({ eyebrow, title, note, href, children, className }: { eyebrow: string; title: string; note: string; href?: string; children: ReactNode; className?: string }) {
  return (
    <Card className={className ?? "border-border/80 shadow-sm"}>
      <CardHeader className="flex flex-row items-start justify-between gap-3 pb-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{eyebrow}</p>
          <CardTitle className="mt-0.5 text-base font-semibold">{title}</CardTitle>
          <p className="mt-0.5 text-xs text-muted-foreground">{note}</p>
        </div>
        {href ? (
          <Link href={href} className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-primary hover:bg-primary/5">
            More <ArrowUpRight className="size-3.5" aria-hidden />
          </Link>
        ) : null}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

const COLLECTIONS: TrendSeries[] = [
  { key: "invoiced", label: "Invoiced", color: SERIES_COLORS[0] },
  { key: "collected", label: "Collected", color: SERIES_COLORS[1] },
];
const ATTENDANCE: TrendSeries[] = [{ key: "attendance_rate", label: "Attendance rate", color: SERIES_COLORS[0] }];

export function DashboardCharts() {
  const range = lastTwelveMonths();
  const series = useQuery({ queryKey: ["analytics", "series"], queryFn: analyticsService.series, retry: false });
  const measures = useQuery({ queryKey: ["analytics", "breakdown-measures"], queryFn: analyticsService.breakdownMeasures, retry: false });
  const has = (key: string) => Boolean(series.data?.some((s) => s.key === key));
  const canEnrolment = Boolean(measures.data?.measures.some((m) => m.key === "enrolment"));

  const collections = useQuery({
    queryKey: ["analytics", "trend", "collections", range],
    queryFn: () => analyticsService.trend({ series: "collections", ...range }),
    enabled: has("collections"),
    retry: false,
  });
  const attendance = useQuery({
    queryKey: ["analytics", "trend", "attendance", range],
    queryFn: () => analyticsService.trend({ series: "attendance", ...range }),
    enabled: has("attendance"),
    retry: false,
  });
  const enrolment = useQuery({
    queryKey: ["analytics", "breakdown", "enrolment", "grade", range],
    queryFn: () => analyticsService.breakdown({ measure: "enrolment", level: "grade", ...range }),
    enabled: canEnrolment,
    retry: false,
  });

  const shown = [has("collections"), has("attendance"), canEnrolment].filter(Boolean).length;
  if (!shown) return null;

  const collectionPoints = toPoints(collections.data, ["invoiced", "collected"]);
  const attendancePoints = toPoints(attendance.data, ["attendance_rate"]);
  const anyCollections = collectionPoints.some((p) => (p.values.invoiced ?? 0) > 0 || (p.values.collected ?? 0) > 0);
  const anyAttendance = attendancePoints.some((p) => p.values.attendance_rate !== null);
  const loading = <p role="status" className="py-16 text-center text-sm text-muted-foreground">Loading…</p>;
  const failed = <ChartEmpty>This chart could not be loaded. Refresh to try again.</ChartEmpty>;

  return (
    <div className="mb-10">
      <div className="mb-4">
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">At a glance</p>
        <h2 className="mt-1 text-xl font-semibold tracking-tight">The last twelve months</h2>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {has("collections") ? (
          <ChartCard eyebrow="Fees" title="Invoiced and collected" note="Each month, base currency." href="/analytics/trends">
            {collections.isLoading ? loading : collections.isError ? failed : anyCollections ? (
              <TrendChart title="Fees invoiced and collected by month" points={collectionPoints} series={COLLECTIONS} unit="money" />
            ) : (
              <ChartEmpty>No invoices or payments in the last twelve months.</ChartEmpty>
            )}
          </ChartCard>
        ) : null}
        {has("attendance") ? (
          <ChartCard eyebrow="Attendance" title="Attendance rate" note="Present marks as a share of counted marks." href="/analytics/trends">
            {attendance.isLoading ? loading : attendance.isError ? failed : anyAttendance ? (
              <TrendChart title="Attendance rate by month" points={attendancePoints} series={ATTENDANCE} unit="percent" />
            ) : (
              <ChartEmpty>No registers taken in the last twelve months.</ChartEmpty>
            )}
          </ChartCard>
        ) : null}
        {canEnrolment ? (
          <ChartCard
            eyebrow="Learners"
            title="Learners by grade"
            note={enrolment.data ? `Active enrolments in ${enrolment.data.academic_year}.` : "Active enrolments this year."}
            href="/analytics"
            className={`border-border/80 shadow-sm ${shown % 2 === 1 ? "lg:col-span-2" : ""}`}
          >
            {enrolment.isLoading ? loading : enrolment.isError ? failed : enrolment.data && enrolment.data.groups.some((g) => Number(g.learners) > 0) ? (
              <div className="grid gap-6 md:grid-cols-5">
                <div className="md:col-span-3">
                  <BarList
                    title="Learners by grade"
                    unit="count"
                    rows={enrolment.data.groups.map((g) => ({ id: g.id, label: g.label, value: Number(g.learners ?? 0) }))}
                  />
                </div>
                <div className="md:col-span-2">
                  <p className="mb-2 text-xs font-medium text-muted-foreground">Girls and boys, whole school</p>
                  <SegmentedBar title="Learners by gender" segments={enrolment.data.composition} />
                </div>
              </div>
            ) : (
              <ChartEmpty>No learners are enrolled this year yet.</ChartEmpty>
            )}
          </ChartCard>
        ) : null}
      </div>
    </div>
  );
}
