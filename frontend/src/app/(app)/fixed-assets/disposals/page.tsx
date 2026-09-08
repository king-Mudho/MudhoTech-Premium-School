"use client";

/**
 * Asset disposals — what left the register, and what it cost or made.
 *
 * ★ The gain or loss is the point, and it is the figure legacy could not have
 * produced. Its depreciation was recomputed inside each report rather than
 * stored, so an asset's book value depended on the day you asked — and a gain
 * measured against a moving book value is not a gain, it is an opinion.
 *
 * Here `accumulated_at_disposal` is snapshotted on the disposal row. The
 * arithmetic is fixed at the moment the asset went, and re-reading this screen
 * next year gives the same answer.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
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
import { fixedAssetsService } from "@/services/fixedassets";
import { DISPOSAL_KIND_LABEL, type DisposalKind } from "@/types/fixedassets";

const ALL = "all";

export default function AssetDisposalsPage() {
  const [search, setSearch] = useState("");
  const [kind, setKind] = useState(ALL);
  const [page, setPage] = useState(1);

  const disposals = useQuery({
    queryKey: ["fixedassets", "disposals", search, kind, page],
    queryFn: () =>
      fixedAssetsService.listDisposals({
        search: search || undefined,
        kind: kind === ALL ? undefined : kind,
        page,
      }),
    placeholderData: keepPreviousData,
  });

  const rows = disposals.data?.results ?? [];
  const totalPages = disposals.data?.total_pages ?? 1;

  return (
    <>
      <PageHeader
        title="Disposals"
        description="What left the register, and the gain or loss fixed at the moment it went."
        crumbs={[{ label: "Fixed Assets" }, { label: "Disposals" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="disposal-search">Search</Label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="disposal-search"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Asset code or name"
                  className="w-72 ps-8"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="disposal-kind">Kind</Label>
              <Select
                value={kind}
                onValueChange={(value) => {
                  setKind(value);
                  setPage(1);
                }}
              >
                <SelectTrigger id="disposal-kind" className="w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>All kinds</SelectItem>
                  {(Object.keys(DISPOSAL_KIND_LABEL) as DisposalKind[]).map(
                    (value) => (
                      <SelectItem key={value} value={value}>
                        {DISPOSAL_KIND_LABEL[value]}
                      </SelectItem>
                    )
                  )}
                </SelectContent>
              </Select>
            </div>
          </div>

          {disposals.isLoading ? (
            <TableSkeleton rows={8} columns={7} />
          ) : disposals.isError ? (
            <ErrorState
              message="Could not load disposals."
              onRetry={() => disposals.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No disposals"
              description="Nothing has left the asset register."
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Asset</TableHead>
                      <TableHead>Name</TableHead>
                      <TableHead className="w-32">Kind</TableHead>
                      <TableHead className="w-32">Date</TableHead>
                      <TableHead className="text-end">Book value</TableHead>
                      <TableHead className="text-end">Proceeds</TableHead>
                      <TableHead className="text-end">Gain / loss</TableHead>
                      <TableHead className="w-28">Posted</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((disposal) => {
                      const loss = Number(disposal.gain_or_loss) < 0;
                      return (
                        <TableRow key={disposal.id}>
                          <TableCell className="tabular-figures font-medium">
                            {disposal.asset_code}
                          </TableCell>
                          <TableCell>{disposal.asset_name}</TableCell>
                          <TableCell>
                            {DISPOSAL_KIND_LABEL[disposal.kind]}
                          </TableCell>
                          <TableCell className="tabular-figures">
                            {disposal.disposal_date}
                          </TableCell>
                          <TableCell className="text-end">
                            <MoneyDisplay amount={disposal.net_book_value} />
                          </TableCell>
                          <TableCell className="text-end">
                            <MoneyDisplay amount={disposal.proceeds} />
                          </TableCell>
                          <TableCell
                            className={`text-end font-medium ${
                              loss ? "text-destructive" : ""
                            }`}
                          >
                            <MoneyDisplay amount={disposal.gain_or_loss} />
                          </TableCell>
                          <TableCell>
                            {disposal.journal_entry_number ? (
                              <Badge variant="outline" className="tabular-figures">
                                {disposal.journal_entry_number}
                              </Badge>
                            ) : (
                              <Badge variant="secondary">Not posted</Badge>
                            )}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {disposals.data?.count} disposal
                  {disposals.data?.count === 1 ? "" : "s"}
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                  >
                    Previous
                  </Button>
                  <span className="tabular-figures">
                    Page {page} of {totalPages}
                  </span>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}
