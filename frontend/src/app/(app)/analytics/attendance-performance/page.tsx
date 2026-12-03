"use client";

/**
 * Attendance against exam performance.
 *
 * ★ Legacy's `attendancevspass` is one of only two BI views that is not a copy
 * of the balance sheet, and the only one attempting a real analysis — but it
 * would have drawn the chart over any sample at all.
 *
 * Here the coefficient is withheld below a floor and the reason is shown in its
 * place. The scatter is still drawn: the data is worth looking at even when the
 * claim is not worth making.
 */

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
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
import { academicsService } from "@/services/academics";
import { analyticsService } from "@/services/analytics";
import { ApiError } from "@/services/client";
import type { InsightRow } from "@/types/analytics";

function Scatter({ rows }: { rows: InsightRow[] }) {
  const width = 640;
  const height = 360;
  const pad = 44;

  const x = (rate: number) => pad + (rate / 100) * (width - pad * 2);
  const y = (score: number) =>
    height - pad - (score / 100) * (height - pad * 2);

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="w-full"
      role="img"
      aria-label={`Attendance against average score for ${rows.length} learners`}
    >
      <line
        x1={pad} y1={height - pad} x2={width - pad} y2={height - pad}
        stroke="currentColor" strokeOpacity={0.25}
      />
      <line
        x1={pad} y1={pad} x2={pad} y2={height - pad}
        stroke="currentColor" strokeOpacity={0.25}
      />
      {[0, 25, 50, 75, 100].map((tick) => (
        <g key={tick}>
          <text
            x={x(tick)} y={height - pad + 16} fontSize={10}
            textAnchor="middle" fill="currentColor" fillOpacity={0.6}
          >
            {tick}%
          </text>
          <text
            x={pad - 8} y={y(tick) + 3} fontSize={10}
            textAnchor="end" fill="currentColor" fillOpacity={0.6}
          >
            {tick}%
          </text>
        </g>
      ))}
      <text
        x={width / 2} y={height - 6} fontSize={11}
        textAnchor="middle" fill="currentColor" fillOpacity={0.7}
      >
        Attendance
      </text>
      <text
        x={12} y={height / 2} fontSize={11}
        textAnchor="middle" fill="currentColor" fillOpacity={0.7}
        transform={`rotate(-90 12 ${height / 2})`}
      >
        Average score
      </text>
      {rows.map((row) => (
        <circle
          key={row.admission_no}
          cx={x(row.attendance_rate)}
          cy={y(row.average_score)}
          r={4}
          fill="currentColor"
          fillOpacity={0.6}
        >
          <title>
            {row.learner}: {row.attendance_rate}% attendance,{" "}
            {row.average_score}% average
          </title>
        </circle>
      ))}
    </svg>
  );
}

export default function AttendancePerformancePage() {
  const year = new Date().getFullYear();
  const [dateFrom, setDateFrom] = useState(`${year}-01-01`);
  const [dateTo, setDateTo] = useState(`${year}-12-31`);
  const [classSection, setClassSection] = useState("all");

  const sections = useQuery({
    queryKey: ["academics", "class-sections", { active: true }],
    queryFn: () =>
      academicsService.listClassSections({ is_active: true, page_size: 200 }),
  });

  const params = {
    date_from: dateFrom,
    date_to: dateTo,
    class_section: classSection === "all" ? undefined : Number(classSection),
  };

  const analysis = useQuery({
    queryKey: ["analytics", "attendance-vs-performance", params],
    queryFn: () => analyticsService.attendanceVsPerformance(params),
  });

  const data = analysis.data;

  return (
    <>
      <PageHeader
        title="Attendance vs Performance"
        description="Whether the learners who attend more score higher."
        crumbs={[{ label: "Analytics" }, { label: "Attendance vs Performance" }]}
      />

      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="space-y-2">
            <Label htmlFor="ap-class">Class</Label>
            <Select value={classSection} onValueChange={setClassSection}>
              <SelectTrigger id="ap-class" className="w-52">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All classes</SelectItem>
                {(sections.data?.results ?? []).map((section) => (
                  <SelectItem key={section.id} value={String(section.id)}>
                    {section.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="ap-from">From</Label>
            <Input
              id="ap-from" type="date" className="w-44"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ap-to">To</Label>
            <Input
              id="ap-to" type="date" className="w-44"
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </div>
          {analysis.isSuccess && <Button variant="outline" asChild>
            <a href={analyticsService.attendanceVsPerformanceCsvUrl(params)}>
              <Download className="size-4" aria-hidden /> Export
            </a>
          </Button>}
        </CardContent>
      </Card>

      {analysis.isLoading ? (
        <TableSkeleton rows={8} columns={4} />
      ) : analysis.isError ? (
        <ErrorState
          message={analysis.error instanceof ApiError && analysis.error.isForbidden
            ? "Select a class you are assigned to teach, or ask an administrator to review your report access."
            : "Could not run the analysis."}
          onRetry={() => analysis.refetch()}
        />
      ) : data && data.sample === 0 ? (
        <EmptyState
          title="Nothing to compare"
          description="No learner in this period has both attendance and marks recorded."
        />
      ) : data ? (
        <div className="space-y-6">
          <Card className={data.reportable ? "" : "border-amber-500/50"}>
            <CardContent className="pt-6">
              <div className="flex items-start gap-3">
                {data.reportable ? null : (
                  <AlertTriangle
                    className="mt-0.5 size-5 shrink-0 text-amber-600"
                    aria-hidden
                  />
                )}
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-medium">
                      {data.reportable
                        ? `Correlation ${data.coefficient}`
                        : "Not enough learners to report a correlation"}
                    </p>
                    <Badge variant="outline">
                      {data.sample} learner{data.sample === 1 ? "" : "s"}
                    </Badge>
                    {data.reportable ? null : (
                      <Badge variant="secondary">
                        {data.minimum_sample} needed
                      </Badge>
                    )}
                  </div>
                  <p className="mt-1 text-sm text-muted-foreground">
                    {data.interpretation}
                  </p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    {data.excluded_note}
                    {data.mean_attendance !== null ? (
                      <>
                        {" "}
                        Mean attendance {data.mean_attendance}%, mean score{" "}
                        {data.mean_score}%.
                      </>
                    ) : null}
                  </p>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">
                Every learner with both measures
              </CardTitle>
            </CardHeader>
            <CardContent>
              <Scatter rows={data.rows} />
            </CardContent>
          </Card>

          <Card>
            <CardContent className="pt-6">
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Admission no</TableHead>
                      <TableHead>Learner</TableHead>
                      <TableHead className="w-32">Class</TableHead>
                      <TableHead className="w-32 text-end">Attendance</TableHead>
                      <TableHead className="w-32 text-end">Average</TableHead>
                      <TableHead className="w-24 text-end">Results</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.rows.map((row) => (
                      <TableRow key={row.admission_no}>
                        <TableCell className="tabular-figures">
                          {row.admission_no}
                        </TableCell>
                        <TableCell>{row.learner}</TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.class_section}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {row.attendance_rate}%
                        </TableCell>
                        <TableCell className="text-end tabular-figures font-medium">
                          {row.average_score}%
                        </TableCell>
                        <TableCell className="text-end tabular-figures text-muted-foreground">
                          {row.results_counted}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </>
  );
}
