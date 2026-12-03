"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { AddBookDialog } from "@/features/library/add-book-dialog";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { libraryService } from "@/services/library";

export default function CataloguePage() {
  const [search, setSearch] = useState("");
  const [availableOnly, setAvailableOnly] = useState(false);

  const filters = { available: availableOnly ? "true" : undefined };

  const catalogue = useQuery({
    queryKey: ["library", "catalogue", filters],
    queryFn: () => libraryService.catalogue(filters),
  });

  const term = search.trim().toLowerCase();
  const rows = (catalogue.data?.rows ?? []).filter(
    (row) =>
      term === "" ||
      row.title.toLowerCase().includes(term) ||
      row.author.toLowerCase().includes(term) ||
      row.accession_no.toLowerCase().includes(term)
  );

  return (
    <>
      <PageHeader
        title="Catalogue"
        description="Availability is counted from loans outstanding, not read from a stored flag."
        crumbs={[{ label: "Library" }, { label: "Catalogue" }]}
        actions={<PermissionGate module="library.book" action="add"><AddBookDialog /></PermissionGate>}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="cat-search">Search</Label>
              <Input
                id="cat-search"
                className="w-72"
                placeholder="Title, author or accession number"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <label className="flex h-9 items-center gap-2 text-sm">
              <Checkbox
                checked={availableOnly}
                onCheckedChange={(c) => setAvailableOnly(c === true)}
              />
              Only titles with a copy free
            </label>
            <Button variant="outline" asChild>
              <a href={libraryService.catalogueCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {catalogue.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : catalogue.isError ? (
            <ErrorState
              message="Could not load the catalogue."
              onRetry={() => catalogue.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No titles"
              description="Nothing matches this search."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Accession</TableHead>
                    <TableHead>Title</TableHead>
                    <TableHead className="w-44">Author</TableHead>
                    <TableHead className="w-24">Rack</TableHead>
                    <TableHead className="w-24 text-end">Copies</TableHead>
                    <TableHead className="w-28 text-end">Available</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.book}>
                      <TableCell className="tabular-figures font-medium">
                        {row.accession_no}
                      </TableCell>
                      <TableCell>
                        {row.title}
                        {row.subject ? (
                          <span className="ms-2 text-xs text-muted-foreground">
                            {row.subject}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.author || "—"}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.rack || "—"}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {row.total_copies}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.available === 0 ? (
                          <Badge variant="outline">None available</Badge>
                        ) : (
                          <span className="tabular-figures font-medium">
                            {row.available}
                          </span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={4}>
                      {catalogue.data?.total_titles} titles
                    </TableCell>
                    <TableCell className="text-end tabular-figures">
                      {catalogue.data?.total_copies}
                    </TableCell>
                    <TableCell className="text-end tabular-figures">
                      {catalogue.data?.total_available}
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
