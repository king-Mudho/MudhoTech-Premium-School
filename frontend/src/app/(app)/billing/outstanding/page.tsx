"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { billingService } from "@/services/billing";
import { settingsService } from "@/services/settings";

export default function OutstandingPage() {
  const [classSection, setClassSection] = useState("all");

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const termId = context.data?.academic_term?.id;

  const classSections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
  });

  const filters = {
    term: termId,
    class_section: classSection === "all" ? undefined : classSection,
  };

  const rows = useQuery({
    queryKey: ["billing", "outstanding", filters],
    queryFn: () => billingService.outstanding(filters),
    enabled: Boolean(termId),
  });

  return (
    <>
      <PageHeader
        title="Outstanding Fees"
        description="Balances computed from actual payments received."
        crumbs={[{ label: "Billing" }, { label: "Outstanding" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="out-class">Class</Label>
              <Select value={classSection} onValueChange={setClassSection}>
                <SelectTrigger id="out-class" className="w-64">
                  <SelectValue placeholder="All classes" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All classes</SelectItem>
                  {classSections.data?.results.map((cs) => (
                    <SelectItem key={cs.id} value={String(cs.id)}>
                      {cs.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {termId ? (
              <Button variant="outline" asChild>
                <a href={billingService.outstandingCsvUrl(filters)}>
                  <Download className="size-4" aria-hidden /> Export CSV
                </a>
              </Button>
            ) : null}
          </div>

          {!termId ? (
            <EmptyState
              title="No current term"
              description="Set a current academic term under Settings → Academic."
            />
          ) : rows.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : rows.isError ? (
            <ErrorState
              message="Could not load outstanding fees."
              onRetry={() => rows.refetch()}
            />
          ) : (rows.data?.length ?? 0) === 0 ? (
            <EmptyState
              title="Nothing outstanding"
              description="Every invoice for this term is settled."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Invoice</TableHead>
                    <TableHead>Learner</TableHead>
                    <TableHead className="w-40">Class</TableHead>
                    <TableHead className="text-end">Total</TableHead>
                    <TableHead className="text-end">Paid</TableHead>
                    <TableHead className="text-end">Balance</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.data?.map((row) => (
                    <TableRow key={row.invoice}>
                      <TableCell className="tabular-figures font-medium">
                        {row.number}
                      </TableCell>
                      <TableCell>
                        {row.learner}
                        <span className="ms-2 tabular-figures text-xs text-muted-foreground">
                          {row.admission_no}
                        </span>
                      </TableCell>
                      <TableCell>{row.class_section}</TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.total} />
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.paid} />
                      </TableCell>
                      <TableCell className="text-end font-medium">
                        <MoneyDisplay amount={row.balance} />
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
