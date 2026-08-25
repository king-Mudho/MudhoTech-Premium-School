"use client";

/**
 * The incident log.
 *
 * ★ MKS's `incident_reports_list()` had a correct `incident can_view` check that
 * nobody could satisfy — the code did not exist — so the screen was
 * Super-Admin-only and unnarrowed. "Only my classes" is the narrowing.
 */

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { disciplineService } from "@/services/discipline";
import { INCIDENT_STATUSES, SEVERITIES } from "@/types/discipline";

export default function IncidentLogPage() {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [severity, setSeverity] = useState("all");
  const [status, setStatus] = useState("all");
  const [mineOnly, setMineOnly] = useState(false);

  const filters = {
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    severity: severity === "all" ? undefined : severity,
    status: status === "all" ? undefined : status,
    mine: mineOnly ? "true" : undefined,
  };

  const log = useQuery({
    queryKey: ["discipline", "log", filters],
    queryFn: () => disciplineService.log(filters),
  });

  const summary = useQuery({
    queryKey: ["discipline", "summary", dateFrom, dateTo],
    queryFn: () =>
      disciplineService.summary({
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      }),
  });

  const rows = log.data?.rows ?? [];
  const summaryRows = summary.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Incident Log"
        description="What has been logged, and how much of it is still open."
        crumbs={[{ label: "Discipline" }, { label: "Incident Log" }]}
      />

      {summaryRows.length > 0 ? (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle className="text-base">By type</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-40">Category</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead className="w-32">Default severity</TableHead>
                    <TableHead className="w-24 text-end">Total</TableHead>
                    <TableHead className="w-24 text-end">Open</TableHead>
                    <TableHead className="w-24 text-end">Closed</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {summaryRows.map((row) => (
                    <TableRow key={row.type}>
                      <TableCell className="text-muted-foreground">
                        {row.category}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.default_severity}
                      </TableCell>
                      <TableCell className="text-end tabular-figures font-medium">
                        {row.total}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.open > 0 ? (
                          <Badge variant="outline" className="tabular-figures">
                            {row.open}
                          </Badge>
                        ) : (
                          <span className="tabular-figures text-muted-foreground">
                            0
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-end tabular-figures text-muted-foreground">
                        {row.closed}
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={3}>Total</TableCell>
                    <TableCell className="text-end tabular-figures">
                      {summary.data?.total}
                    </TableCell>
                    <TableCell colSpan={2} />
                  </TableRow>
                </TableBody>
              </Table>
            </div>
            <div className="mt-3">
              <Button variant="outline" size="sm" asChild>
                <a
                  href={disciplineService.summaryCsvUrl({
                    date_from: dateFrom || undefined,
                    date_to: dateTo || undefined,
                  })}
                >
                  <Download className="size-4" aria-hidden /> Export summary
                </a>
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="lg-from">From</Label>
              <Input
                id="lg-from"
                type="date"
                value={dateFrom}
                onChange={(event) => setDateFrom(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="lg-to">To</Label>
              <Input
                id="lg-to"
                type="date"
                value={dateTo}
                onChange={(event) => setDateTo(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="lg-sev">Severity</Label>
              <Select value={severity} onValueChange={setSeverity}>
                <SelectTrigger id="lg-sev" className="w-40">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Any severity</SelectItem>
                  {SEVERITIES.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="lg-status">Status</Label>
              <Select value={status} onValueChange={setStatus}>
                <SelectTrigger id="lg-status" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Any status</SelectItem>
                  {INCIDENT_STATUSES.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <label className="flex h-9 items-center gap-2 text-sm">
              <Checkbox
                checked={mineOnly}
                onCheckedChange={(checked) => setMineOnly(checked === true)}
              />
              Only my classes
            </label>
            <Button variant="outline" asChild>
              <a href={disciplineService.logCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {log.isLoading ? (
            <TableSkeleton rows={8} columns={7} />
          ) : log.isError ? (
            <ErrorState
              message="Could not load the incident log."
              onRetry={() => log.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing logged"
              description={
                mineOnly
                  ? "No incidents for the learners in your classes."
                  : "No incidents match this filter."
              }
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-28">Reference</TableHead>
                    <TableHead>Learner</TableHead>
                    <TableHead className="w-28">Class</TableHead>
                    <TableHead className="w-40">Type</TableHead>
                    <TableHead className="w-28">Severity</TableHead>
                    <TableHead className="w-28">Occurred</TableHead>
                    <TableHead className="w-32">Status</TableHead>
                    <TableHead className="w-28">Guardian</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.incident}>
                      <TableCell className="tabular-figures font-medium">
                        {row.reference}
                      </TableCell>
                      <TableCell>
                        {row.name}
                        <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                          {row.admission_no}
                        </span>
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.class_section || "—"}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.type}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            row.severity === "critical" ? "destructive" : "outline"
                          }
                        >
                          {row.severity_display}
                        </Badge>
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.occurred_on}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.status_display}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.guardian_informed_on ?? "—"}
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={8}>
                      {log.data?.total} incident
                      {log.data?.total === 1 ? "" : "s"}
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
