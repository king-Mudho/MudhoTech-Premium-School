"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { useState } from "react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { analyticsService } from "@/services/analytics";
import { formatDecimal } from "@/lib/format-decimal.mjs";

const MEASURES: Record<string, string> = { attendance: "attendance_rate", collections: "collected", discipline: "incidents" };

export function InsightTrend({ from, to }: { from: string; to: string }) {
  const [choice, setChoice] = useState("");
  const available = useQuery({ queryKey: ["analytics", "series"], queryFn: analyticsService.series });
  const selected = available.data?.find((item) => item.key === choice)?.key ?? available.data?.[0]?.key ?? "";
  const trend = useQuery({
    queryKey: ["analytics", "overview-trend", selected, from, to],
    queryFn: () => analyticsService.trend({ series: selected, date_from: from, date_to: to }),
    enabled: Boolean(selected && from && to && from <= to),
  });
  const measure = MEASURES[selected] ?? trend.data?.measures[0];
  const points = (trend.data?.points ?? []).slice(-12);
  const numbers = points.map((point) => {
    const value = measure ? point[measure] : null;
    const number = value === null || value === undefined ? null : Number(value);
    return number !== null && Number.isFinite(number) ? number : null;
  });
  const scale = Math.max(1, ...numbers.filter((value): value is number => value !== null));
  const valid = numbers.some((value) => value !== null);
  const unit = selected === "attendance" ? "%" : selected === "collections" ? "base currency" : "";

  if (available.isSuccess && !available.data.length) return null;
  return <Card className="mt-8 overflow-hidden border-border/80 shadow-sm">
    <CardHeader className="flex flex-wrap flex-row items-start justify-between gap-4"><div><p className="text-xs font-semibold uppercase tracking-wider text-primary">Over time</p><CardTitle className="mt-1 text-lg font-semibold">Monthly trend</CardTitle><p className="mt-1 text-sm text-muted-foreground">A closer look at the selected period.</p></div><div className="flex flex-wrap items-center gap-2"><Select value={selected} onValueChange={setChoice} disabled={!available.data?.length}><SelectTrigger aria-label="Trend series" className="w-48"><SelectValue placeholder="Choose a series" /></SelectTrigger><SelectContent>{available.data?.map((item) => <SelectItem key={item.key} value={item.key}>{item.label}</SelectItem>)}</SelectContent></Select><Link href="/analytics/trends" className="inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm font-medium text-primary hover:bg-primary/5">Details <ArrowUpRight className="size-4" aria-hidden /></Link></div></CardHeader>
    <CardContent>
      {available.isLoading || trend.isLoading ? <p role="status" className="py-12 text-center text-sm text-muted-foreground">Loading trend…</p> : available.isError || trend.isError ? <p className="py-12 text-center text-sm text-muted-foreground">The trend is unavailable for this period. Try a shorter date range or open Trends for details.</p> : !from || !to || from > to ? <p className="py-12 text-center text-sm text-muted-foreground">Choose a valid date range to view the trend.</p> : !valid ? <p className="py-12 text-center text-sm text-muted-foreground">No values are available for this period.</p> : <>
        <div className="relative rounded-xl bg-muted/30 px-3 pb-2 pt-4"><svg viewBox="0 0 600 160" role="img" aria-label={`${trend.data?.label ?? "Monthly"} trend, last ${points.length} months`} className="h-44 w-full text-primary" preserveAspectRatio="none"><line x1="0" y1="145" x2="600" y2="145" stroke="currentColor" strokeOpacity="0.15" />{points.map((point, index) => { const value = numbers[index]; if (value === null) return null; const width = 600 / points.length; const height = Math.max(value === 0 ? 2 : 4, (value / scale) * 125); const raw = measure ? point[measure] : null; return <rect key={point.month} x={index * width + width * 0.22} y={145 - height} width={width * 0.56} height={height} rx="4" fill="currentColor" opacity="0.8"><title>{point.month}: {typeof raw === "string" ? formatDecimal(raw) : raw}</title></rect>; })}</svg><div className="flex justify-between gap-1 text-[10px] text-muted-foreground">{points.map((point) => <span key={point.month} className="min-w-0 truncate text-center" style={{ width: `${100 / points.length}%` }}>{point.month.slice(5)}</span>)}</div></div>
        <table className="sr-only"><caption>{trend.data?.label} monthly values{unit ? ` (${unit})` : ""}</caption><thead><tr><th>Month</th><th>Value</th></tr></thead><tbody>{points.map((point) => { const raw = measure ? point[measure] : null; return <tr key={point.month}><th>{point.month}</th><td>{raw === null || raw === undefined ? "No data" : typeof raw === "string" ? formatDecimal(raw) : raw}</td></tr>; })}</tbody></table>
        <p className="mt-3 text-xs leading-relaxed text-muted-foreground">{measure?.replace(/_/g, " ")}{unit ? ` (${unit})` : ""} · {points[0]?.month} to {points.at(-1)?.month}. Hover over a bar for its recorded value; missing values are not plotted.</p>
      </>}
    </CardContent>
  </Card>;
}
