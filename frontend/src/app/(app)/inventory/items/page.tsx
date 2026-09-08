"use client";

/**
 * The item catalogue.
 *
 * ★ `on_hand` is summed from movements, never stored. Legacy kept a
 * `qnty_on_hand` column and wrote `$leftquantity = $quantity2 - $quantityuser`
 * straight back into it with no guard, which is how the uniform stock in the
 * dumps reached **-85**. A quantity you cannot derive is a quantity you cannot
 * trust, so this one has no column to corrupt.
 *
 * `reorder_level` is the other half: a catalogue that cannot tell you what is
 * running out is a list, not a stock system.
 */

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertTriangle, Search } from "lucide-react";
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
import { inventoryService } from "@/services/inventory";

const ALL = "all";

export default function InventoryItemsPage() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState(ALL);
  const [page, setPage] = useState(1);

  const categories = useQuery({
    queryKey: ["inventory", "categories"],
    queryFn: () => inventoryService.listCategories({ page_size: 100 }),
  });

  const items = useQuery({
    queryKey: ["inventory", "items", search, category, page],
    queryFn: () =>
      inventoryService.listItems({
        search: search || undefined,
        category: category === ALL ? undefined : Number(category),
        page,
      }),
    placeholderData: keepPreviousData,
  });

  const rows = items.data?.results ?? [];
  const totalPages = items.data?.total_pages ?? 1;

  return (
    <>
      <PageHeader
        title="Items"
        description="The catalogue. Quantities are summed from movements, never stored."
        crumbs={[{ label: "Inventory" }, { label: "Items" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="item-search">Search</Label>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute start-2.5 top-2.5 size-4 text-muted-foreground"
                  aria-hidden
                />
                <Input
                  id="item-search"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder="Code or name"
                  className="w-72 ps-8"
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="item-category">Category</Label>
              <Select
                value={category}
                onValueChange={(value) => {
                  setCategory(value);
                  setPage(1);
                }}
              >
                <SelectTrigger id="item-category" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL}>All categories</SelectItem>
                  {categories.data?.results.map((row) => (
                    <SelectItem key={row.id} value={String(row.id)}>
                      {row.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          {items.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : items.isError ? (
            <ErrorState message="Could not load items." onRetry={() => items.refetch()} />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No items"
              description="Add an item before receiving stock against it."
            />
          ) : (
            <>
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-32">Code</TableHead>
                      <TableHead>Item</TableHead>
                      <TableHead className="w-44">Category</TableHead>
                      <TableHead className="w-24">Unit</TableHead>
                      <TableHead className="text-end">Unit cost</TableHead>
                      <TableHead className="text-end">On hand</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((item) => {
                      const low =
                        item.reorder_level > 0 && item.on_hand <= item.reorder_level;
                      return (
                        <TableRow key={item.id}>
                          <TableCell className="tabular-figures font-medium">
                            {item.code}
                          </TableCell>
                          <TableCell>
                            {item.name}
                            {!item.is_active ? (
                              <Badge variant="outline" className="ms-2">
                                Inactive
                              </Badge>
                            ) : null}
                          </TableCell>
                          <TableCell>{item.category_name}</TableCell>
                          <TableCell>{item.unit}</TableCell>
                          <TableCell className="text-end">
                            <MoneyDisplay amount={item.unit_cost} />
                          </TableCell>
                          <TableCell className="text-end tabular-figures">
                            <span
                              className={
                                low ? "inline-flex items-center gap-1 font-medium" : ""
                              }
                            >
                              {low ? (
                                <AlertTriangle
                                  className="size-3.5 text-amber-600"
                                  aria-label="At or below the reorder level"
                                />
                              ) : null}
                              {item.on_hand}
                            </span>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>

              <div className="flex items-center justify-between text-sm text-muted-foreground">
                <span className="tabular-figures">
                  {items.data?.count} item{items.data?.count === 1 ? "" : "s"}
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
