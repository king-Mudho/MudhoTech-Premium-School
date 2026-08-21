"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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

export default function StockPage() {
  const [storeId, setStoreId] = useState("all");
  const [lowOnly, setLowOnly] = useState(false);

  const stores = useQuery({
    queryKey: ["inventory", "stores"],
    queryFn: () => inventoryService.listStores({ page_size: 100 }),
  });

  const filters = {
    store: storeId === "all" ? undefined : storeId,
    low: lowOnly ? "true" : undefined,
  };

  const stock = useQuery({
    queryKey: ["inventory", "stock", filters],
    queryFn: () => inventoryService.stock(filters),
  });

  const rows = stock.data?.rows ?? [];
  const lowCount = rows.filter((row) => row.below_reorder).length;

  return (
    <>
      <PageHeader
        title="Stock"
        description="On hand is summed from movements, and each movement's direction comes from its kind — never from a stored sign."
        crumbs={[{ label: "Inventory" }, { label: "Stock" }]}
      />

      {lowCount > 0 && !lowOnly ? (
        <Card className="mb-6 border-amber-500/40">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <AlertTriangle className="size-4 text-amber-500" aria-hidden />
            <span>
              <span className="font-medium">{lowCount}</span>{" "}
              {lowCount === 1 ? "item is" : "items are"} at or below the reorder
              level.
            </span>
            <Button variant="outline" size="sm" onClick={() => setLowOnly(true)}>
              Show only those
            </Button>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="st-store">Store</Label>
              <Select value={storeId} onValueChange={setStoreId}>
                <SelectTrigger id="st-store" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All stores</SelectItem>
                  {stores.data?.results.map((store) => (
                    <SelectItem key={store.id} value={String(store.id)}>
                      {store.code} — {store.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <label className="flex h-9 items-center gap-2 text-sm">
              <Checkbox
                checked={lowOnly}
                onCheckedChange={(c) => setLowOnly(c === true)}
              />
              Only items needing reorder
            </label>
            <Button variant="outline" asChild>
              <a href={inventoryService.stockCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {stock.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : stock.isError ? (
            <ErrorState
              message="Could not load stock."
              onRetry={() => stock.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No stock"
              description="Nothing matches this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-28">Code</TableHead>
                    <TableHead>Item</TableHead>
                    <TableHead className="w-36">Category</TableHead>
                    <TableHead className="w-28 text-end">On hand</TableHead>
                    <TableHead className="w-28 text-end">Reorder at</TableHead>
                    <TableHead className="text-end">Value</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.item}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>
                        {row.name}
                        <span className="ms-2 text-xs text-muted-foreground">
                          {row.unit}
                        </span>
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.category}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.below_reorder ? (
                          <Badge variant="outline" className="tabular-figures">
                            {row.on_hand}
                          </Badge>
                        ) : (
                          <span className="tabular-figures font-medium">
                            {row.on_hand}
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-end tabular-figures text-muted-foreground">
                        {row.reorder_level}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.value} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={5}>
                      {stock.data?.total_items} items
                    </TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={stock.data?.total_value} />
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
