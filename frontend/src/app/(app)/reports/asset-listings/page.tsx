"use client";

/**
 * Asset listings.
 *
 * ★ The three reports legacy's sidebar linked to and never built —
 * `asset_type_listing`, `depreciation_method_listing` and
 * `physical_location_listing` had no controller method and no view file. Here
 * they are one screen with a grouping, not three copy-pasted files.
 */

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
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
import { reportingService } from "@/services/reporting";
import { ASSET_GROUPINGS, type AssetGrouping } from "@/types/reporting";

function money(value: string) {
  return Number(value).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export default function AssetListingsPage() {
  const [groupBy, setGroupBy] = useState<AssetGrouping>("category");

  const listing = useQuery({
    queryKey: ["reporting", "asset-listings", groupBy],
    queryFn: () => reportingService.assetListing({ group_by: groupBy }),
  });

  const data = listing.data;

  return (
    <>
      <PageHeader
        title="Asset Listings"
        description="What the school holds, and where it is."
        crumbs={[{ label: "Reports" }, { label: "Asset Listings" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="space-y-2">
              <Label htmlFor="al-group">Group by</Label>
              <Select
                value={groupBy}
                onValueChange={(value) => setGroupBy(value as AssetGrouping)}
              >
                <SelectTrigger id="al-group" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {ASSET_GROUPINGS.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button variant="outline" asChild>
              <a
                href={reportingService.assetListingCsvUrl({ group_by: groupBy })}
              >
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </div>

          {listing.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : listing.isError ? (
            <ErrorState
              message="Could not load the asset listing."
              onRetry={() => listing.refetch()}
            />
          ) : !data || data.groups.length === 0 ? (
            <EmptyState
              title="No assets"
              description="Nothing in the register yet."
            />
          ) : (
            <>
              <p className="text-sm text-muted-foreground">
                {data.total_assets} asset{data.total_assets === 1 ? "" : "s"} ·
                cost {money(data.total_cost)} · book value{" "}
                {money(data.total_net_book_value)}
              </p>

              {data.groups.map((group) => (
                <div key={group.label} className="space-y-2">
                  <h3 className="text-sm font-medium">
                    {data.group_label}: {group.label}{" "}
                    <span className="text-muted-foreground">
                      ({group.count})
                    </span>
                  </h3>
                  <div className="overflow-x-auto rounded-md border">
                    <Table className="financial">
                      <TableHeader>
                        <TableRow>
                          <TableHead className="w-28">Code</TableHead>
                          <TableHead>Asset</TableHead>
                          <TableHead className="w-32">Location</TableHead>
                          <TableHead className="w-28 text-end">Cost</TableHead>
                          <TableHead className="w-32 text-end">
                            Depreciation
                          </TableHead>
                          <TableHead className="w-28 text-end">
                            Impairment
                          </TableHead>
                          <TableHead className="w-32 text-end">
                            Book value
                          </TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {group.rows.map((row) => (
                          <TableRow key={row.code}>
                            <TableCell className="tabular-figures">
                              {row.code}
                            </TableCell>
                            <TableCell>
                              {row.name}
                              {row.serial_number ? (
                                <span className="ms-2 text-xs text-muted-foreground">
                                  {row.serial_number}
                                </span>
                              ) : null}
                            </TableCell>
                            <TableCell className="text-muted-foreground">
                              {row.location || "—"}
                            </TableCell>
                            <TableCell className="text-end tabular-figures">
                              {money(row.cost)}
                            </TableCell>
                            <TableCell className="text-end tabular-figures">
                              {money(row.accumulated_depreciation)}
                            </TableCell>
                            <TableCell className="text-end tabular-figures">
                              {money(row.impairment)}
                            </TableCell>
                            <TableCell className="text-end tabular-figures font-medium">
                              {money(row.net_book_value)}
                            </TableCell>
                          </TableRow>
                        ))}
                        <TableRow className="font-medium">
                          <TableCell colSpan={3}>Subtotal</TableCell>
                          <TableCell className="text-end tabular-figures">
                            {money(group.cost)}
                          </TableCell>
                          <TableCell className="text-end tabular-figures">
                            {money(group.accumulated_depreciation)}
                          </TableCell>
                          <TableCell className="text-end tabular-figures">
                            {money(group.impairment)}
                          </TableCell>
                          <TableCell className="text-end tabular-figures">
                            {money(group.net_book_value)}
                          </TableCell>
                        </TableRow>
                      </TableBody>
                    </Table>
                  </div>
                </div>
              ))}
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}
