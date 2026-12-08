"use client";

/**
 * The school dashboard.
 *
 * ★ Each tile says where its figure came from and what it counts, and a figure
 * with no denominator says so rather than showing 0. Legacy's BI dashboard
 * checked no permission at all, re-derived every number in a view file, and
 * nine of its sibling reports rendered a balance sheet whatever their title.
 */

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight, BarChart3, CalendarDays, ChartNoAxesCombined } from "lucide-react";

import { StatCard, StatGrid } from "@/components/shared/stat-card";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { analyticsService } from "@/services/analytics";
import { BreakdownExplorer } from "@/features/analytics/breakdown-explorer";
import { InsightTrend } from "@/features/analytics/insight-trend";
import type { Kpi } from "@/types/analytics";
import { formatDecimal } from "@/lib/format-decimal.mjs";

function render(kpi: Kpi) {
  if (kpi.value === null) return "—";
  if (kpi.unit === "money") return formatDecimal(kpi.value);
  const n = Number(kpi.value);
  if (kpi.unit === "percent") return `${n.toFixed(1)}%`;
  return n.toLocaleString();
}

export default function AnalyticsDashboardPage() {
  const year = new Date().getFullYear();
  const [dateFrom, setDateFrom] = useState(`${year}-01-01`);
  const [dateTo, setDateTo] = useState(`${year}-12-31`);

  const params = { date_from: dateFrom, date_to: dateTo };
  const dashboard = useQuery({
    queryKey: ["analytics", "dashboard", params],
    queryFn: () => analyticsService.dashboard(params),
  });

  const kpis = dashboard.data?.kpis ?? [];

  return (
    <>
      <div className="mb-7 flex flex-wrap items-end justify-between gap-4"><div><p className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">Insights & reporting</p><h1 className="mt-2 text-3xl font-semibold tracking-tight">School analytics</h1><p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted-foreground">Explore the figures available to your role, from enrolment and attendance to fees and results.</p></div><div className="flex flex-wrap gap-2"><Link href="/analytics/trends" className="inline-flex items-center gap-2 rounded-xl border bg-card px-4 py-2.5 text-sm font-medium shadow-sm transition-colors hover:bg-accent"><ChartNoAxesCombined className="size-4 text-primary" aria-hidden /> View trends <ArrowUpRight className="size-3.5" aria-hidden /></Link><Link href="/analytics/attendance-performance" className="inline-flex items-center gap-2 rounded-xl border bg-card px-4 py-2.5 text-sm font-medium shadow-sm transition-colors hover:bg-accent"><BarChart3 className="size-4 text-primary" aria-hidden /> Attendance & results <ArrowUpRight className="size-3.5" aria-hidden /></Link></div></div>

      <Card className="mb-8 border-primary/10 bg-gradient-to-r from-primary/[0.06] via-card to-card">
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="mr-auto min-w-48 self-center"><p className="flex items-center gap-2 text-sm font-semibold"><CalendarDays className="size-4 text-primary" aria-hidden /> Reporting period</p><p className="mt-1 text-xs text-muted-foreground">Choose the dates for your overview.</p></div>
          <div className="space-y-2">
            <Label htmlFor="db-from">From</Label>
            <Input
              id="db-from"
              type="date"
              className="w-44"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="db-to">To</Label>
            <Input
              id="db-to"
              type="date"
              className="w-44"
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </div>
          {dashboard.data ? (
            <p className="pb-2 text-sm text-muted-foreground">
              Academic year {dashboard.data.academic_year}
            </p>
          ) : null}
        </CardContent>
      </Card>

      <div className="mb-4"><p className="text-xs font-semibold uppercase tracking-wider text-primary">Performance overview</p><h2 className="mt-1 text-xl font-semibold tracking-tight">Key figures</h2></div>
      {dashboard.isLoading ? (
        <TableSkeleton rows={4} columns={3} />
      ) : dashboard.isError ? (
        <ErrorState
          message="Could not load the dashboard."
          onRetry={() => dashboard.refetch()}
        />
      ) : kpis.length === 0 ? (
        <EmptyState
          title="Nothing to show"
          description="You can open the dashboard, but none of the figures on it are yours to see."
        />
      ) : (
        <StatGrid>
          {kpis.map((kpi) => (
            <StatCard
              key={kpi.key}
              label={kpi.label}
              value={render(kpi)}
              sub={kpi.unavailable || undefined}
              hint={`${kpi.note}${kpi.unit === "money" ? " · base currency" : ""}  ·  from ${kpi.module}`}
            />
          ))}
        </StatGrid>
      )}
      <InsightTrend from={dateFrom} to={dateTo} />
      <BreakdownExplorer from={dateFrom} to={dateTo} />
    </>
  );
}
