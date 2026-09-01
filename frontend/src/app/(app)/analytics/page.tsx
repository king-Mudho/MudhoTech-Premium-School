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
import { Info } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { analyticsService } from "@/services/analytics";
import type { Kpi } from "@/types/analytics";

function render(kpi: Kpi) {
  if (kpi.value === null) return "—";
  const n = Number(kpi.value);
  if (kpi.unit === "percent") return `${n.toFixed(1)}%`;
  if (kpi.unit === "money")
    return n.toLocaleString(undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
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
      <PageHeader
        title="School Dashboard"
        description="Headline numbers across enrolment, attendance, fees, results and discipline."
        crumbs={[{ label: "Analytics" }]}
      />

      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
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
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {kpis.map((kpi) => (
            <li key={kpi.key}>
              <Card className="h-full">
                <CardContent className="pt-6">
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm text-muted-foreground">{kpi.label}</p>
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <button type="button" aria-label={`About ${kpi.label}`}>
                          <Info
                            className="size-4 text-muted-foreground"
                            aria-hidden
                          />
                        </button>
                      </TooltipTrigger>
                      <TooltipContent className="max-w-xs">
                        <p>{kpi.note}</p>
                        <p className="mt-1 text-xs opacity-70">
                          From {kpi.module}
                        </p>
                      </TooltipContent>
                    </Tooltip>
                  </div>
                  <p className="mt-2 text-2xl font-semibold tabular-figures">
                    {render(kpi)}
                  </p>
                  {kpi.unavailable ? (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {kpi.unavailable}
                    </p>
                  ) : null}
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
