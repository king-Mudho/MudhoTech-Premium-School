"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";

export default function AcademicSettingsPage() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canEdit = can("administration.academic_term", "change");

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 50 }),
  });

  const setCurrentTerm = useMutation({
    mutationFn: (id: number) => settingsService.setCurrentTerm(id),
    onSuccess: (term) => {
      toast.success(`${term.name} is now the current term.`);
      queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not update the term."
      );
    },
  });

  return (
    <>
      <PageHeader
        title="Academic Years & Terms"
        description="Three terms per year. Term dates drive billing, so they must be accurate."
        crumbs={[{ label: "Settings", href: "/settings/school" }, { label: "Academic" }]}
      />

      {years.isLoading ? (
        <TableSkeleton rows={4} columns={5} />
      ) : years.isError ? (
        <ErrorState
          message="Could not load academic years."
          onRetry={() => years.refetch()}
        />
      ) : (years.data?.results.length ?? 0) === 0 ? (
        <EmptyState
          title="No academic years yet"
          description="Create an academic year to begin. Terms are defined inside it."
        />
      ) : (
        <div className="space-y-4">
          {years.data?.results.map((year) => (
            <Card key={year.id}>
              <CardHeader className="flex flex-row items-center justify-between space-y-0">
                <div className="flex items-center gap-2">
                  <CardTitle>{year.name}</CardTitle>
                  {year.is_current ? <Badge>Current</Badge> : null}
                </div>
                <p className="text-sm text-muted-foreground">
                  {year.start_date} → {year.end_date}
                </p>
              </CardHeader>
              <CardContent>
                {year.terms.length === 0 ? (
                  <EmptyState
                    title="No terms defined"
                    description="This year has no terms. Billing cannot run without them."
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead className="w-16">#</TableHead>
                          <TableHead>Term</TableHead>
                          <TableHead>Starts</TableHead>
                          <TableHead>Ends</TableHead>
                          <TableHead className="text-end">Status</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {year.terms.map((term) => (
                          <TableRow key={term.id}>
                            <TableCell className="tabular-figures">
                              {term.sequence}
                            </TableCell>
                            <TableCell className="font-medium">{term.name}</TableCell>
                            <TableCell className="tabular-figures">
                              {term.start_date}
                            </TableCell>
                            <TableCell className="tabular-figures">
                              {term.end_date}
                            </TableCell>
                            <TableCell className="text-end">
                              {term.is_current ? (
                                <span className="inline-flex items-center gap-1.5 text-sm font-medium text-primary">
                                  <CheckCircle2 className="size-4" aria-hidden />
                                  Current
                                </span>
                              ) : canEdit ? (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={setCurrentTerm.isPending}
                                  onClick={() => setCurrentTerm.mutate(term.id)}
                                >
                                  Set current
                                </Button>
                              ) : (
                                <span className="text-sm text-muted-foreground">—</span>
                              )}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
