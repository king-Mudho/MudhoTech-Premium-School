"use client";

/**
 * The price list — what each class is charged, per term.
 *
 * ★ This is the screen legacy did not really have. `student_fees_master.amount`
 * is the column that should hold what a learner was charged, and it is `0.00`
 * on **all 95 live rows** — never written. Every legacy screen re-derived the
 * charge from `fee_groups_feetype` at read time, which is why a price change
 * retrospectively altered last term's invoices and why no two of its fee reports
 * agreed.
 *
 * Here the structure is a price list and the invoice is a copy of it, taken at
 * the moment the charge was raised. Editing a structure changes what the *next*
 * invoice costs, and nothing else.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { ManageDiscountsDialog } from "@/features/billing/manage-discounts-dialog";
import { ManageFeeTypesDialog } from "@/features/billing/manage-fee-types-dialog";
import {
  AddStructureLineDialog,
  NewFeeStructureDialog,
} from "@/features/billing/fee-structure-dialogs";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { billingService } from "@/services/billing";
import { settingsService } from "@/services/settings";

const ALL = "all";

export default function FeeStructurePage() {
  const [year, setYear] = useState(ALL);
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canEdit = can("billing.fee_structure", "change");
  const canManageDiscounts = can("billing.discount", "add");

  const deleteLine = useMutation({
    mutationFn: (lineId: number) => billingService.deleteStructureLine(lineId),
    onSuccess: () => {
      toast.success("Charge removed.");
      void queryClient.invalidateQueries({ queryKey: ["billing", "fee-structures"] });
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not remove the charge."
      );
    },
  });

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 100 }),
  });

  const structures = useQuery({
    queryKey: ["billing", "fee-structures", year],
    queryFn: () =>
      billingService.listStructures({
        academic_year: year === ALL ? undefined : Number(year),
        page_size: 100,
      }),
  });

  const rows = structures.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Fee Structure"
        description="What each class is charged, per term. An invoice copies this; it does not follow it."
        crumbs={[{ label: "Billing" }, { label: "Fee Structure" }]}
        actions={
          canEdit || canManageDiscounts ? (
            <div className="flex flex-wrap gap-2">
              {canEdit ? <ManageFeeTypesDialog /> : null}
              {canManageDiscounts ? <ManageDiscountsDialog /> : null}
              {canEdit ? <NewFeeStructureDialog /> : null}
            </div>
          ) : null
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="space-y-2">
            <Label htmlFor="structure-year">Academic year</Label>
            <Select value={year} onValueChange={setYear}>
              <SelectTrigger id="structure-year" className="w-52">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL}>All years</SelectItem>
                {years.data?.results.map((row) => (
                  <SelectItem key={row.id} value={String(row.id)}>
                    {row.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {structures.isLoading ? (
            <TableSkeleton rows={6} columns={4} />
          ) : structures.isError ? (
            <ErrorState
              message="Could not load fee structures."
              onRetry={() => structures.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No fee structures"
              description="A structure prices one or more fee types for a term."
            />
          ) : null}
        </CardContent>
      </Card>

      {rows.map((structure) => (
        <Card key={structure.id}>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="text-base">{structure.name}</CardTitle>
              <p className="mt-1 text-sm text-muted-foreground">
                {structure.academic_year_name} · {structure.term_name}
                {structure.class_level_name
                  ? ` · ${structure.class_level_name}`
                  : " · every class"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {!structure.is_active ? (
                <Badge variant="outline">Inactive</Badge>
              ) : null}
              <span className="text-sm text-muted-foreground">Total</span>
              <span className="text-lg font-medium">
                <MoneyDisplay amount={structure.total} />
              </span>
              {canEdit ? <AddStructureLineDialog structureId={structure.id} /> : null}
            </div>
          </CardHeader>
          <CardContent>
            {structure.lines.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                This structure prices nothing, so an invoice raised from it would
                come to zero.
              </p>
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Fee type</TableHead>
                      <TableHead className="w-40">Due</TableHead>
                      <TableHead className="text-end">Amount</TableHead>
                      {canEdit ? <TableHead className="w-12" /> : null}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {structure.lines.map((line) => (
                      <TableRow key={line.id}>
                        <TableCell>{line.fee_type_name}</TableCell>
                        <TableCell className="tabular-figures">
                          {line.due_on ?? "—"}
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={line.amount} />
                        </TableCell>
                        {canEdit ? (
                          <TableCell className="text-end">
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              disabled={deleteLine.isPending}
                              onClick={() => deleteLine.mutate(line.id)}
                            >
                              <Trash2 className="size-4" aria-hidden />
                              <span className="sr-only">
                                Remove {line.fee_type_name}
                              </span>
                            </Button>
                          </TableCell>
                        ) : null}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      ))}
    </>
  );
}
