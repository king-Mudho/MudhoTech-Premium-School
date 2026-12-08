"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { attendanceService } from "@/services/attendance";
import { settingsService } from "@/services/settings";

function isoDaysAgo(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export default function AttendanceReportPage() {
  const [classSection, setClassSection] = useState("");
  const [dateFrom, setDateFrom] = useState(isoDaysAgo(30));
  const [dateTo, setDateTo] = useState(isoDaysAgo(0));

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const yearId = context.data?.academic_year?.id;

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const report = useQuery({
    queryKey: ["attendance", "report", classSection, dateFrom, dateTo, yearId],
    queryFn: () =>
      attendanceService.report(yearId!, Number(classSection), dateFrom, dateTo),
    enabled: Boolean(classSection) && Boolean(yearId),
  });

  return (
    <>
      <PageHeader
        title="Attendance Report"
        description="Daily present/absent totals per class. Holidays are excluded from attendance rates."
        crumbs={[{ label: "Attendance" }, { label: "Report" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="rep-class">Class</Label>
              <Select value={classSection} onValueChange={setClassSection}>
                <SelectTrigger id="rep-class" className="w-64">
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

            <div className="space-y-2">
              <Label htmlFor="rep-from">From</Label>
              <Input
                id="rep-from"
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="w-44"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="rep-to">To</Label>
              <Input
                id="rep-to"
                type="date"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
                className="w-44"
              />
            </div>

            {classSection && yearId ? (
              <Button variant="outline" asChild>
                <a
                  href={attendanceService.reportCsvUrl(
                    yearId,
                    Number(classSection),
                    dateFrom,
                    dateTo
                  )}
                >
                  <Download className="size-4" aria-hidden /> Export CSV
                </a>
              </Button>
            ) : null}
          </div>

          {!classSection ? (
            <EmptyState
              title="Select a class"
              description="Choose a class and date range to see attendance."
            />
          ) : report.isLoading ? (
            <TableSkeleton rows={6} columns={6} />
          ) : report.isError ? (
            <ErrorState
              message="Could not load the report."
              onRetry={() => report.refetch()}
            />
          ) : (report.data?.length ?? 0) === 0 ? (
            <EmptyState
              title="No attendance recorded"
              description="No registers were taken for this class in that period."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>Date</TableHead>
                    <TableHead className="text-end">Present</TableHead>
                    <TableHead className="text-end">Absent</TableHead>
                    <TableHead className="text-end">Holiday</TableHead>
                    <TableHead className="text-end">Total</TableHead>
                    <TableHead className="text-end">Rate</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {report.data?.map((day) => (
                    <TableRow key={day.date}>
                      <TableCell className="tabular-figures font-medium">
                        {day.date}
                      </TableCell>
                      <TableCell className="tabular-figures text-end">
                        {day.present}
                      </TableCell>
                      <TableCell className="tabular-figures text-end">
                        {day.absent}
                      </TableCell>
                      <TableCell className="tabular-figures text-end">
                        {day.holiday}
                      </TableCell>
                      <TableCell className="tabular-figures text-end">
                        {day.total}
                      </TableCell>
                      <TableCell className="tabular-figures text-end">
                        {/* BR-ATT-005: holiday marks are not counted in the rate. */}
                        {day.total - day.holiday > 0
                          ? `${((day.present / (day.total - day.holiday)) * 100).toFixed(1)}%`
                          : "—"}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
