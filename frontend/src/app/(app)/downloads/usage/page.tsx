"use client";

/**
 * What is being downloaded, and what nobody has touched.
 *
 * ★ Legacy could not answer either question: its `download()` wrote no trace,
 * so a school had no way to tell who had taken a file or whether anything in
 * the centre was read at all.
 */

import { useQuery } from "@tanstack/react-query";
import { Download as DownloadIcon } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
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
import { downloadsService } from "@/services/downloads";
import { formatBytes } from "@/types/downloads";

export default function DownloadUsagePage() {
  const [categoryId, setCategoryId] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const categories = useQuery({
    queryKey: ["downloads", "categories"],
    queryFn: () => downloadsService.listCategories({ page_size: 100 }),
  });

  const filters = {
    category: categoryId === "all" ? undefined : categoryId,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
  };

  const usage = useQuery({
    queryKey: ["downloads", "usage", filters],
    queryFn: () => downloadsService.usage(filters),
  });

  const idle = useQuery({
    queryKey: ["downloads", "never-fetched", { category: filters.category }],
    queryFn: () => downloadsService.neverFetched({ category: filters.category }),
  });

  const rows = usage.data?.rows ?? [];
  const idleRows = idle.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Download Usage"
        description="Who is taking what, and what nobody has taken."
        crumbs={[{ label: "Download Center" }, { label: "Usage" }]}
      />

      <Card className="mb-6">
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">
            {usage.data?.total_fetches ?? 0} fetches across{" "}
            {usage.data?.total ?? 0} files
          </CardTitle>
          <Button variant="outline" size="sm" asChild>
            <a href={downloadsService.usageCsvUrl(filters)}>
              <DownloadIcon className="size-4" aria-hidden /> Export
            </a>
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="us-cat">Category</Label>
              <Select value={categoryId} onValueChange={setCategoryId}>
                <SelectTrigger id="us-cat" className="w-52">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All categories</SelectItem>
                  {(categories.data?.results ?? []).map((category) => (
                    <SelectItem key={category.id} value={String(category.id)}>
                      {category.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="us-from">From</Label>
              <Input
                id="us-from"
                type="date"
                className="w-40"
                value={dateFrom}
                onChange={(event) => setDateFrom(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="us-to">To</Label>
              <Input
                id="us-to"
                type="date"
                className="w-40"
                value={dateTo}
                onChange={(event) => setDateTo(event.target.value)}
              />
            </div>
          </div>

          {usage.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : usage.isError ? (
            <ErrorState
              message="Could not load usage."
              onRetry={() => usage.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing to report"
              description="No files match this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead>File</TableHead>
                    <TableHead className="w-40">Category</TableHead>
                    <TableHead className="w-36">Shared with</TableHead>
                    <TableHead className="w-24 text-end">Size</TableHead>
                    <TableHead className="w-24 text-end">Fetches</TableHead>
                    <TableHead className="w-24 text-end">People</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.download}>
                      <TableCell>
                        <div className="font-medium">{row.title}</div>
                        <p className="text-xs text-muted-foreground">
                          {row.uploaded_by || "—"} · {row.shared_on}
                        </p>
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.category}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">{row.visibility_display}</Badge>
                      </TableCell>
                      <TableCell className="text-end tabular-figures text-muted-foreground">
                        {formatBytes(row.size_bytes)}
                      </TableCell>
                      <TableCell className="text-end tabular-figures font-medium">
                        {row.fetches}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.people}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">
            Never fetched · {idle.data?.total ?? 0}
          </CardTitle>
          <Button variant="outline" size="sm" asChild>
            <a
              href={downloadsService.neverFetchedCsvUrl({
                category: filters.category,
              })}
            >
              <DownloadIcon className="size-4" aria-hidden /> Export
            </a>
          </Button>
        </CardHeader>
        <CardContent>
          {idle.isLoading ? (
            <TableSkeleton rows={5} columns={4} />
          ) : idle.isError ? (
            <ErrorState
              message="Could not load that list."
              onRetry={() => idle.refetch()}
            />
          ) : idleRows.length === 0 ? (
            <EmptyState
              title="Everything has been read"
              description="Every file on offer has been fetched at least once."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>File</TableHead>
                    <TableHead className="w-40">Category</TableHead>
                    <TableHead className="w-32">Shared on</TableHead>
                    <TableHead className="w-32 text-end">Days idle</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {idleRows.map((row) => (
                    <TableRow key={row.download}>
                      <TableCell className="font-medium">{row.title}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.category}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.shared_on}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.days_since}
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
