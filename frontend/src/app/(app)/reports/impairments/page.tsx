"use client";

/**
 * Asset impairments.
 *
 * ★ Legacy's depreciation calculation set `$impairements = 0` and never
 * computed it, and the "Asset Impairments" menu entry loaded the balance sheet
 * view with no data behind it. Impairment existed as a variable set to zero and
 * a link to a skeleton.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, TrendingDown } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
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
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/services/client";
import { fixedAssetsService } from "@/services/fixedassets";
import { reportingService } from "@/services/reporting";

function money(value: string) {
  return Number(value).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function ImpairmentsPage() {
  const queryClient = useQueryClient();

  const [assetId, setAssetId] = useState("");
  const [recoverable, setRecoverable] = useState("");
  const [reason, setReason] = useState("");
  const [on, setOn] = useState("");

  const report = useQuery({
    queryKey: ["reporting", "impairments"],
    queryFn: () => reportingService.impairments(),
  });

  const assets = useQuery({
    queryKey: ["fixedassets", "assets", { in_use: true }],
    queryFn: () =>
      fixedAssetsService.listAssets({ status: "in_use", page_size: 200 }),
  });

  const impair = useMutation({
    mutationFn: () =>
      reportingService.impair({
        asset: Number(assetId),
        recoverable_amount: recoverable,
        reason,
        impairment_date: on || undefined,
      }),
    onSuccess: (result) => {
      toast.success(`Written down by ${money(result.loss)}.`);
      setAssetId("");
      setRecoverable("");
      setReason("");
      setOn("");
      void queryClient.invalidateQueries({ queryKey: ["reporting"] });
      void queryClient.invalidateQueries({ queryKey: ["fixedassets"] });
    },
    onError: (error) =>
      toast.error(message(error, "Could not record that impairment.")),
  });

  const rows = report.data?.rows ?? [];
  const canImpair =
    assetId !== "" && recoverable.trim() !== "" && reason.trim() !== "";

  return (
    <>
      <PageHeader
        title="Asset Impairments"
        description="Assets written down below what the books say they are worth."
        crumbs={[{ label: "Reports" }, { label: "Impairments" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">
              {report.data?.total ?? 0} write-down
              {report.data?.total === 1 ? "" : "s"} ·{" "}
              {money(report.data?.total_loss ?? "0")} recognised
            </CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={reportingService.impairmentsCsvUrl()}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            {report.isLoading ? (
              <TableSkeleton rows={5} columns={5} />
            ) : report.isError ? (
              <ErrorState
                message="Could not load impairments."
                onRetry={() => report.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="Nothing written down"
                description="No asset has been impaired."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Asset</TableHead>
                      <TableHead className="w-28">Date</TableHead>
                      <TableHead className="w-28 text-end">Carrying</TableHead>
                      <TableHead className="w-28 text-end">
                        Recoverable
                      </TableHead>
                      <TableHead className="w-28 text-end">Loss</TableHead>
                      <TableHead className="w-24">Posted</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          <div className="font-medium">
                            {row.asset_code} {row.asset_name}
                          </div>
                          <p className="text-xs text-muted-foreground">
                            {row.category} · {row.reason}
                          </p>
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.impairment_date}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {money(row.carrying_amount)}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {money(row.recoverable_amount)}
                        </TableCell>
                        <TableCell className="text-end tabular-figures font-medium">
                          {money(row.loss)}
                        </TableCell>
                        <TableCell>
                          <Badge variant={row.posted ? "default" : "outline"}>
                            {row.posted ? "Posted" : "Not posted"}
                          </Badge>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <PermissionGate
          module="fixedassets.asset"
          action="approve"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                Writing an asset down recognises a loss and posts to the ledger,
                so it needs approval rights on the asset register.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Write an asset down</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="im-asset">Asset</Label>
                <Select value={assetId} onValueChange={setAssetId}>
                  <SelectTrigger id="im-asset">
                    <SelectValue placeholder="Choose one" />
                  </SelectTrigger>
                  <SelectContent>
                    {(assets.data?.results ?? []).map((asset) => (
                      <SelectItem key={asset.id} value={String(asset.id)}>
                        {asset.code} — {asset.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <Label htmlFor="im-amount">Recoverable amount</Label>
                <Input
                  id="im-amount"
                  inputMode="decimal"
                  value={recoverable}
                  onChange={(event) => setRecoverable(event.target.value)}
                />
                <p className="text-xs text-muted-foreground">
                  What the asset is now judged to be worth. It must be below the
                  current carrying amount — writing an asset up is a revaluation,
                  not an impairment.
                </p>
              </div>

              <div className="space-y-2">
                <Label htmlFor="im-date">Date</Label>
                <Input
                  id="im-date"
                  type="date"
                  value={on}
                  onChange={(event) => setOn(event.target.value)}
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="im-reason">Reason</Label>
                <Textarea
                  id="im-reason"
                  rows={3}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                />
              </div>

              <Button
                className="w-full"
                disabled={!canImpair || impair.isPending}
                onClick={() => impair.mutate()}
              >
                <TrendingDown className="size-4" aria-hidden /> Write down
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
