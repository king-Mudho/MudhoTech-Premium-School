"use client";

/**
 * Uniform stock levels — legacy's `Unifstocklevel`.
 *
 * ★ Legacy read `uniformitem.quantity`, a `varchar(200)` on the catalogue row
 * that only the uniform module ever wrote to. These figures come from the same
 * stock ledger the storekeeper uses, so the two can no longer disagree.
 */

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
import { uniformsService } from "@/services/uniforms";

export default function UniformStockPage() {
  const [storeId, setStoreId] = useState("all");
  const [productId, setProductId] = useState("all");
  const [lowOnly, setLowOnly] = useState(false);

  const stores = useQuery({
    queryKey: ["inventory", "stores"],
    queryFn: () => inventoryService.listStores({ page_size: 100 }),
  });

  const products = useQuery({
    queryKey: ["uniforms", "products"],
    queryFn: () => uniformsService.listProducts({ page_size: 100 }),
  });

  const filters = {
    store: storeId === "all" ? undefined : storeId,
    product: productId === "all" ? undefined : productId,
    low: lowOnly ? "true" : undefined,
  };

  const stock = useQuery({
    queryKey: ["uniforms", "stock", filters],
    queryFn: () => uniformsService.stock(filters),
  });

  const rows = stock.data?.rows ?? [];
  const lowCount = rows.filter((row) => row.below_reorder).length;

  return (
    <>
      <PageHeader
        title="Uniform Stock"
        description="On hand is summed from stock movements — the shop and the storeroom read the same ledger."
        crumbs={[{ label: "Uniforms" }, { label: "Stock" }]}
      />

      {lowCount > 0 && !lowOnly ? (
        <Card className="mb-6 border-amber-500/40">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <AlertTriangle className="size-4 text-amber-500" aria-hidden />
            <span>
              <span className="font-medium">{lowCount}</span>{" "}
              {lowCount === 1 ? "line is" : "lines are"} at or below the reorder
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
              <Label htmlFor="us-store">Store</Label>
              <Select value={storeId} onValueChange={setStoreId}>
                <SelectTrigger id="us-store" className="w-56">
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
            <div className="space-y-2">
              <Label htmlFor="us-product">Garment</Label>
              <Select value={productId} onValueChange={setProductId}>
                <SelectTrigger id="us-product" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All garments</SelectItem>
                  {products.data?.results.map((product) => (
                    <SelectItem key={product.id} value={String(product.id)}>
                      {product.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <label className="flex h-9 items-center gap-2 text-sm">
              <Checkbox
                checked={lowOnly}
                onCheckedChange={(checked) => setLowOnly(checked === true)}
              />
              Only lines needing reorder
            </label>
            <Button variant="outline" asChild>
              <a href={uniformsService.stockCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {stock.isLoading ? (
            <TableSkeleton rows={8} columns={7} />
          ) : stock.isError ? (
            <ErrorState
              message="Could not load uniform stock."
              onRetry={() => stock.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No uniform stock"
              description="Nothing matches this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-40">Code</TableHead>
                    <TableHead>Garment</TableHead>
                    <TableHead className="w-24">Size</TableHead>
                    <TableHead className="w-28 text-end">On hand</TableHead>
                    <TableHead className="w-28 text-end">Price</TableHead>
                    <TableHead className="text-end">At cost</TableHead>
                    <TableHead className="text-end">At retail</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.variant}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>
                        {row.product}
                        {row.colour ? (
                          <span className="ms-2 text-xs text-muted-foreground">
                            {row.colour}
                            {row.style ? ` · ${row.style}` : ""}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.size || "—"}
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
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.selling_price} />
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.value_at_cost} />
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.value_at_retail} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={5}>{rows.length} lines</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={stock.data?.total_at_cost} />
                    </TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={stock.data?.total_at_retail} />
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
