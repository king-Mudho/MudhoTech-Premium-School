"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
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
import { RegisterAssetDialog } from "@/features/fixedassets/register-asset-dialog";
import { fixedAssetsService } from "@/services/fixedassets";
import { ASSET_STATUS_LABEL } from "@/types/fixedassets";

export default function AssetRegisterPage() {
  const [status, setStatus] = useState("in_use");
  const [categoryId, setCategoryId] = useState("all");

  const categories = useQuery({
    queryKey: ["fixedassets", "categories"],
    queryFn: () => fixedAssetsService.listCategories({ page_size: 100 }),
  });

  const filters = {
    status: status === "all" ? undefined : status,
    category: categoryId === "all" ? undefined : categoryId,
  };

  const register = useQuery({
    queryKey: ["fixedassets", "register", filters],
    queryFn: () => fixedAssetsService.register(filters),
  });

  const rows = register.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Asset Register"
        description="Cost, accumulated depreciation and net book value — all derived from posted depreciation runs."
        crumbs={[{ label: "Fixed Assets" }, { label: "Register" }]}
        actions={
          <PermissionGate module="fixedassets.asset" action="add">
            <RegisterAssetDialog />
          </PermissionGate>
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="ar-status">Status</Label>
              <Select value={status} onValueChange={setStatus}>
                <SelectTrigger id="ar-status" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  {Object.entries(ASSET_STATUS_LABEL).map(([value, label]) => (
                    <SelectItem key={value} value={value}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="ar-category">Category</Label>
              <Select value={categoryId} onValueChange={setCategoryId}>
                <SelectTrigger id="ar-category" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All categories</SelectItem>
                  {categories.data?.results.map((category) => (
                    <SelectItem key={category.id} value={String(category.id)}>
                      {category.code} — {category.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button variant="outline" asChild>
              <a href={fixedAssetsService.registerCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {register.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : register.isError ? (
            <ErrorState
              message="Could not load the asset register."
              onRetry={() => register.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No assets"
              description="Add the first asset, or widen the filters."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-28">Code</TableHead>
                    <TableHead>Asset</TableHead>
                    <TableHead className="w-40">Category</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="text-end">Cost</TableHead>
                    <TableHead className="text-end">Depreciation</TableHead>
                    <TableHead className="text-end">Net book value</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.id}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>
                        {row.name}
                        {row.location ? (
                          <span className="ms-2 text-xs text-muted-foreground">
                            {row.location}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.category}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={row.status === "in_use" ? "secondary" : "outline"}
                        >
                          {ASSET_STATUS_LABEL[row.status] ?? row.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.cost} />
                      </TableCell>
                      <TableCell className="text-end text-muted-foreground">
                        <MoneyDisplay amount={row.accumulated_depreciation} />
                      </TableCell>
                      <TableCell className="text-end font-medium">
                        <MoneyDisplay amount={row.net_book_value} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={4}>Total</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={register.data?.total_cost} />
                    </TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay
                        amount={register.data?.total_accumulated_depreciation}
                      />
                    </TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={register.data?.total_net_book_value} />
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
