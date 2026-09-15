"use client";

/**
 * Grading scales.
 *
 * ★ BR-EXAM-001: MKS queried `grades` with `mark_from <= mark <= mark_upto` and
 * took whatever row came back first — no active filter, nothing stopping
 * overlapping or gapped bands, so the grade a mark resolved to depended on row
 * order. Here bands cannot overlap (enforced in `GradeBand.clean`) and one
 * scale is the default.
 *
 * Read-only: scales and their bands are seeded and a change to a live grading
 * scale re-grades historical marks, so it is done deliberately against the API,
 * not from a list screen.
 */

import { useQuery } from "@tanstack/react-query";
import { Star } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { settingsService } from "@/services/settings";

export default function GradingScalesPage() {
  const scales = useQuery({
    queryKey: ["settings", "grade-scales"],
    queryFn: () => settingsService.listGradeScales({ page_size: 100 }),
  });

  const rows = scales.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Grading Scales"
        description="Percentage bands map a mark to a grade. Bands cannot overlap, and one scale is the school default."
        crumbs={[{ label: "Settings" }, { label: "Grading Scales" }]}
      />

      {scales.isLoading ? (
        <TableSkeleton rows={5} columns={4} />
      ) : scales.isError ? (
        <ErrorState
          message="Could not load grading scales."
          onRetry={() => scales.refetch()}
        />
      ) : rows.length === 0 ? (
        <EmptyState
          title="No grading scales"
          description="Run seed_foundation, or add a scale through the API. Examinations needs at least a default scale."
        />
      ) : (
        <div className="space-y-4">
          {rows.map((scale) => {
            const bands = [...scale.bands].sort(
              (a, b) => Number(b.mark_from) - Number(a.mark_from)
            );
            return (
              <Card key={scale.id}>
                <CardHeader className="flex flex-row items-center justify-between space-y-0">
                  <div className="flex items-center gap-2">
                    <CardTitle className="text-base">{scale.name}</CardTitle>
                    {scale.is_default ? (
                      <Badge className="gap-1">
                        <Star className="size-3" aria-hidden /> Default
                      </Badge>
                    ) : null}
                    {!scale.is_active ? (
                      <Badge variant="outline">Inactive</Badge>
                    ) : null}
                  </div>
                  {scale.description ? (
                    <p className="text-sm text-muted-foreground">
                      {scale.description}
                    </p>
                  ) : null}
                </CardHeader>
                <CardContent>
                  {bands.length === 0 ? (
                    <EmptyState
                      title="No bands"
                      description="This scale has no bands, so no mark resolves to a grade under it."
                    />
                  ) : (
                    <div className="overflow-x-auto rounded-md border">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead className="w-24">Grade</TableHead>
                            <TableHead>Description</TableHead>
                            <TableHead className="w-40 text-end">
                              Mark range
                            </TableHead>
                            <TableHead className="w-24 text-end">Points</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {bands.map((band) => (
                            <TableRow key={band.id}>
                              <TableCell className="font-medium">
                                {band.name}
                              </TableCell>
                              <TableCell className="text-muted-foreground">
                                {band.description || "—"}
                              </TableCell>
                              <TableCell className="text-end tabular-figures">
                                {band.mark_from} – {band.mark_to}
                              </TableCell>
                              <TableCell className="text-end tabular-figures">
                                {band.points ?? "—"}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </>
  );
}
