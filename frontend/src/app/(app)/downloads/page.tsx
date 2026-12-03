"use client";

/**
 * The download centre — what has been shared with you.
 *
 * ★ The list and the file agree, because both ask `visible_to()`. Legacy had
 * two controllers with two different ideas of who could see what, and its
 * `download()` — in both of them — checked nothing at all before handing over
 * a file named by a URI segment.
 */

import { useQuery } from "@tanstack/react-query";
import { Download as DownloadIcon, FileText } from "lucide-react";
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
import { downloadsService } from "@/services/downloads";
import { formatBytes } from "@/types/downloads";

export default function DownloadCenterPage() {
  const [categoryId, setCategoryId] = useState("all");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  const categories = useQuery({
    queryKey: ["downloads", "categories", { active: true }],
    queryFn: () =>
      downloadsService.listCategories({ is_active: true, page_size: 100 }),
  });

  const filters = {
    category: categoryId === "all" ? undefined : categoryId,
    search: search || undefined,
    // A reader only ever sees what is being offered; this narrows the manager's
    // view to the same thing.
    available: "true",
    page_size: 50,
    page,
  };

  const files = useQuery({
    queryKey: ["downloads", "files", filters],
    queryFn: () => downloadsService.listFiles(filters),
  });

  const rows = files.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Download Center"
        description="Files the school has shared with you."
        crumbs={[{ label: "Download Center" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="dl-category">Category</Label>
              <Select value={categoryId} onValueChange={(value) => { setCategoryId(value); setPage(1); }}>
                <SelectTrigger id="dl-category" className="w-56">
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
              <Label htmlFor="dl-search">Search</Label>
              <Input
                id="dl-search"
                className="w-64"
                placeholder="Title or file name"
                value={search}
                onChange={(event) => { setSearch(event.target.value); setPage(1); }}
              />
            </div>
          </div>

          {files.isLoading ? (
            <TableSkeleton rows={8} columns={5} />
          ) : files.isError ? (
            <ErrorState
              message="Could not load the download centre."
              onRetry={() => files.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing shared with you"
              description="When the school shares a file with you, it appears here."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>File</TableHead>
                    <TableHead className="w-40">Category</TableHead>
                    <TableHead className="w-24 text-end">Size</TableHead>
                    <TableHead className="w-32">Available until</TableHead>
                    <TableHead className="w-28" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell>
                        <div className="flex items-start gap-2">
                          <FileText
                            className="mt-0.5 size-4 shrink-0 text-muted-foreground"
                            aria-hidden
                          />
                          <div>
                            <div className="font-medium">{row.title}</div>
                            {row.note ? (
                              <p className="text-xs text-muted-foreground">
                                {row.note}
                              </p>
                            ) : null}
                            <p className="text-xs text-muted-foreground">
                              {row.original_name}
                            </p>
                          </div>
                        </div>
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.category_name}
                      </TableCell>
                      <TableCell className="text-end tabular-figures text-muted-foreground">
                        {formatBytes(row.size_bytes)}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.available_until ?? "—"}
                      </TableCell>
                      <TableCell>
                        {row.is_available ? (
                          <Button variant="outline" size="sm" asChild>
                            {/*
                              A plain link: the session cookie rides along and
                              the browser honours Content-Disposition. The server
                              checks the caller before it opens the file.
                            */}
                            <a href={downloadsService.fetchUrl(row.id)}>
                              <DownloadIcon className="size-4" aria-hidden /> Get
                            </a>
                          </Button>
                        ) : (
                          <Badge variant="outline">Withdrawn</Badge>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
          {files.data && files.data.total_pages > 1 ? (
            <div className="flex items-center justify-between gap-3 text-sm">
              <span>Page {page} of {files.data.total_pages} · {files.data.count} files</span>
              <div className="flex gap-2"><Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>Previous</Button><Button variant="outline" size="sm" disabled={page >= files.data.total_pages} onClick={() => setPage((current) => current + 1)}>Next</Button></div>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </>
  );
}
