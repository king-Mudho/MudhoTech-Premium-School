"use client";

/**
 * One measure, month by month.
 *
 * ★ Legacy's 41 BI methods each produced a single figure for a date range, so
 * "is collection improving?" could only be answered by running the same screen
 * twelve times and writing the answers down.
 *
 * The chart is inline SVG rather than a charting dependency: one series of at
 * most sixty points does not need one, and the table below it carries the same
 * numbers for anyone who would rather read them.
 */

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { analyticsService } from "@/services/analytics";
import type { TrendPoint } from "@/types/analytics";

function label(measure: string) {
  return measure.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

function format(value: string | number | null) {
  if (value === null || value === undefined) return "—";
  const n = Number(value);
  return Number.isInteger(n)
    ? n.toLocaleString()
    : n.toLocaleString(undefined, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });
}

/**
 * A line for one measure. Points with a null value break the line rather than
 * being drawn at zero — BR-BI-005: a month with no registers is not a month of
 * 0% attendance.
 */
function Sparkline({
  points,
  measure,
}: {
  points: TrendPoint[];
  measure: string;
}) {
  const width = 640;
  const height = 180;
  const pad = 28;

  const values = points.map((p) => {
    const v = p[measure];
    return v === null || v === undefined ? null : Number(v);
  });
  const present = values.filter((v): v is number => v !== null);
  if (present.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-muted-foreground">
        Nothing recorded for {label(measure).toLowerCase()} in this range.
      </p>
    );
  }

  const max = Math.max(...present, 0);
  const min = Math.min(...present, 0);
  const span = max - min || 1;
  const step = points.length > 1 ? (width - pad * 2) / (points.length - 1) : 0;

  const x = (i: number) => pad + i * step;
  const y = (v: number) => height - pad - ((v - min) / span) * (height - pad * 2);

  // Split into unbroken runs so a null month leaves a gap.
  const runs: { i: number; v: number }[][] = [];
  let run: { i: number; v: number }[] = [];
  values.forEach((v, i) => {
    if (v === null) {
      if (run.length) runs.push(run);
      run = [];
    } else {
      run.push({ i, v });
    }
  });
  if (run.length) runs.push(run);

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="w-full"
      role="img"
      aria-label={`${label(measure)} by month, ${present.length} of ${points.length} months recorded`}
    >
      <line
        x1={pad} y1={height - pad} x2={width - pad} y2={height - pad}
        stroke="currentColor" strokeOpacity={0.2}
      />
      {runs.map((segment, index) => (
        <polyline
          key={index}
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          points={segment.map((p) => `${x(p.i)},${y(p.v)}`).join(" ")}
        />
      ))}
      {runs.flat().map((p) => (
        <circle key={p.i} cx={x(p.i)} cy={y(p.v)} r={3} fill="currentColor">
          <title>
            {points[p.i].month}: {format(p.v)}
          </title>
        </circle>
      ))}
      <text x={pad} y={14} fontSize={11} fill="currentColor" fillOpacity={0.6}>
        {format(max)}
      </text>
      <text
        x={pad} y={height - pad - 4} fontSize={11}
        fill="currentColor" fillOpacity={0.6}
      >
        {format(min)}
      </text>
    </svg>
  );
}

export default function TrendsPage() {
  const year = new Date().getFullYear();
  const [series, setSeries] = useState("");
  const [dateFrom, setDateFrom] = useState(`${year}-01-01`);
  const [dateTo, setDateTo] = useState(`${year}-12-31`);

  const available = useQuery({
    queryKey: ["analytics", "series"],
    queryFn: () => analyticsService.series(),
  });

  const chosen = series || available.data?.[0]?.key || "";
  const params = { series: chosen, date_from: dateFrom, date_to: dateTo };

  const trend = useQuery({
    queryKey: ["analytics", "trend", params],
    queryFn: () => analyticsService.trend(params),
    enabled: chosen !== "",
  });

  const data = trend.data;

  return (
    <>
      <PageHeader
        title="Trends"
        description="The same measure, month by month."
        crumbs={[{ label: "Analytics" }, { label: "Trends" }]}
      />

      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="space-y-2">
            <Label htmlFor="tr-series">Series</Label>
            <Select value={chosen} onValueChange={setSeries}>
              <SelectTrigger id="tr-series" className="w-56">
                <SelectValue placeholder="Choose one" />
              </SelectTrigger>
              <SelectContent>
                {(available.data ?? []).map((option) => (
                  <SelectItem key={option.key} value={option.key}>
                    {option.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="tr-from">From</Label>
            <Input
              id="tr-from" type="date" className="w-44"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="tr-to">To</Label>
            <Input
              id="tr-to" type="date" className="w-44"
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </div>
          {chosen ? (
            <Button variant="outline" asChild>
              <a href={analyticsService.trendCsvUrl(params)}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          ) : null}
        </CardContent>
      </Card>

      {available.isSuccess && (available.data ?? []).length === 0 ? (
        <EmptyState
          title="No series available"
          description="None of the trends draw on data you have access to."
        />
      ) : trend.isLoading ? (
        <TableSkeleton rows={6} columns={3} />
      ) : trend.isError ? (
        <ErrorState
          message="Could not load that trend."
          onRetry={() => trend.refetch()}
        />
      ) : data ? (
        <div className="space-y-6">
          {data.measures.map((measure) => (
            <Card key={measure}>
              <CardHeader>
                <CardTitle className="text-base">
                  {data.label} · {label(measure)}
                </CardTitle>
              </CardHeader>
              <CardContent>
                <Sparkline points={data.points} measure={measure} />
              </CardContent>
            </Card>
          ))}

          <Card>
            <CardHeader>
              <CardTitle className="text-base">
                {data.months} month{data.months === 1 ? "" : "s"}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-28">Month</TableHead>
                      {data.measures.map((measure) => (
                        <TableHead key={measure} className="text-end">
                          {label(measure)}
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.points.map((point) => (
                      <TableRow key={point.month}>
                        <TableCell className="tabular-figures">
                          {point.month}
                        </TableCell>
                        {data.measures.map((measure) => (
                          <TableCell
                            key={measure}
                            className="text-end tabular-figures"
                          >
                            {format(point[measure])}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              <p className="mt-2 text-xs text-muted-foreground">
                A dash is a month with no denominator — no register taken, or
                nothing invoiced. It is not a zero.
              </p>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </>
  );
}
