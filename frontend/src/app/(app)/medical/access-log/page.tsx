"use client";

/**
 * ★ Who has looked at health data.
 *
 * The report legacy could not produce. Neither `medical`, `medical_details` nor
 * `allergies` had a `created_at`, an `updated_at`, or any notion of a read —
 * `date_captured` was a hand-formatted string that overflowed its own column.
 */

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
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
import { learnersService } from "@/services/learners";
import { medicalService } from "@/services/medical";

export default function MedicalAccessLogPage() {
  const [learnerId, setLearnerId] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const learners = useQuery({
    queryKey: ["learners", "for-medical"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const filters = {
    learner: learnerId === "all" ? undefined : learnerId,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
  };

  const log = useQuery({
    queryKey: ["medical", "access-log", filters],
    queryFn: () => medicalService.accessLog(filters),
  });

  const rows = log.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Medical Access Log"
        description="Every read of a health record, and who made it."
        crumbs={[{ label: "Medical" }, { label: "Access Log" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="al-learner">Learner</Label>
              <Select value={learnerId} onValueChange={setLearnerId}>
                <SelectTrigger id="al-learner" className="w-72">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All learners</SelectItem>
                  {learners.data?.results.map((learner) => (
                    <SelectItem key={learner.id} value={String(learner.id)}>
                      {learner.admission_no} — {learner.first_name}{" "}
                      {learner.last_name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="al-from">From</Label>
              <Input
                id="al-from"
                type="date"
                value={dateFrom}
                onChange={(event) => setDateFrom(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="al-to">To</Label>
              <Input
                id="al-to"
                type="date"
                value={dateTo}
                onChange={(event) => setDateTo(event.target.value)}
              />
            </div>
            <Button variant="outline" asChild>
              <a href={medicalService.accessLogCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {log.isLoading ? (
            <TableSkeleton rows={8} columns={5} />
          ) : log.isError ? (
            <ErrorState
              message="Could not load the access log."
              onRetry={() => log.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing recorded"
              description="No health record has been opened for this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-48">When</TableHead>
                    <TableHead className="w-40">Who</TableHead>
                    <TableHead>Learner</TableHead>
                    <TableHead className="w-44">Action</TableHead>
                    <TableHead className="w-32">Note</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {new Date(row.accessed_at).toLocaleString()}
                      </TableCell>
                      <TableCell className="font-medium">{row.user}</TableCell>
                      <TableCell>
                        {row.learner}
                        <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                          {row.admission_no}
                        </span>
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">{row.action}</Badge>
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {row.note || "—"}
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={5}>
                      {log.data?.total} access
                      {log.data?.total === 1 ? "" : "es"} recorded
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
