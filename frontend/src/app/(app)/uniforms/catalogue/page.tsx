"use client";

/**
 * The uniform catalogue.
 *
 * ★ Legacy's `uniformitem` was a hand-rolled EAV — six `varchar` group/value
 * pairs for size, style, colour and gender — with cost, price and quantity all
 * `varchar(200)` on the same row. Here a garment has variants, each variant has
 * real attributes, and its stock lives in the inventory ledger.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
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
import { ApiError } from "@/services/client";
import { uniformsService } from "@/services/uniforms";

const GENDERS = [
  { value: "any", label: "Any" },
  { value: "boy", label: "Boys" },
  { value: "girl", label: "Girls" },
];

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function UniformCataloguePage() {
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [productFilter, setProductFilter] = useState("all");

  const [productCode, setProductCode] = useState("");
  const [productName, setProductName] = useState("");

  const [variantProduct, setVariantProduct] = useState("");
  const [size, setSize] = useState("");
  const [colour, setColour] = useState("");
  const [style, setStyle] = useState("");
  const [gender, setGender] = useState("any");
  const [price, setPrice] = useState("");
  const [cost, setCost] = useState("");
  const [reorder, setReorder] = useState("0");

  const products = useQuery({
    queryKey: ["uniforms", "products"],
    queryFn: () => uniformsService.listProducts({ page_size: 100 }),
  });

  const variantFilters = {
    search: search || undefined,
    product: productFilter === "all" ? undefined : productFilter,
    page_size: 100,
  };

  const variants = useQuery({
    queryKey: ["uniforms", "variants", variantFilters],
    queryFn: () => uniformsService.listVariants(variantFilters),
  });

  const createProduct = useMutation({
    mutationFn: () =>
      uniformsService.createProduct({ code: productCode, name: productName }),
    onSuccess: (product) => {
      toast.success(`${product.name} added.`);
      setProductCode("");
      setProductName("");
      void queryClient.invalidateQueries({ queryKey: ["uniforms", "products"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that garment.")),
  });

  const createVariant = useMutation({
    mutationFn: () =>
      uniformsService.createVariant({
        product: Number(variantProduct),
        size,
        colour,
        style,
        gender,
        selling_price: price,
        unit_cost: cost || "0",
        reorder_level: Number(reorder) || 0,
      }),
    onSuccess: (variant) => {
      toast.success(`${variant.label} added as ${variant.item_code}.`);
      setSize("");
      setColour("");
      setStyle("");
      setPrice("");
      setCost("");
      void queryClient.invalidateQueries({ queryKey: ["uniforms"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that variant.")),
  });

  const rows = variants.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Uniform Catalogue"
        description="Size, colour and style are fields — not group/value text pairs. Stock lives in the inventory ledger."
        crumbs={[{ label: "Uniforms" }, { label: "Catalogue" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-56 flex-1 space-y-2">
                <Label htmlFor="uc-search">Search</Label>
                <Input
                  id="uc-search"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Code, garment, size or colour"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="uc-product">Garment</Label>
                <Select value={productFilter} onValueChange={setProductFilter}>
                  <SelectTrigger id="uc-product" className="w-56">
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
            </div>

            {variants.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : variants.isError ? (
              <ErrorState
                message="Could not load the catalogue."
                onRetry={() => variants.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No variants"
                description="Add a garment, then a size to sell it in."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-40">Code</TableHead>
                      <TableHead>Garment</TableHead>
                      <TableHead className="w-20">Size</TableHead>
                      <TableHead className="w-24">For</TableHead>
                      <TableHead className="w-24 text-end">On hand</TableHead>
                      <TableHead className="w-28 text-end">Cost</TableHead>
                      <TableHead className="w-28 text-end">Price</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((variant) => (
                      <TableRow key={variant.id}>
                        <TableCell className="tabular-figures font-medium">
                          {variant.item_code}
                        </TableCell>
                        <TableCell>
                          {variant.product_name}
                          {variant.colour ? (
                            <span className="ms-2 text-xs text-muted-foreground">
                              {variant.colour}
                            </span>
                          ) : null}
                          {!variant.is_active ? (
                            <Badge variant="outline" className="ms-2">
                              Retired
                            </Badge>
                          ) : null}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {variant.size || "—"}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {GENDERS.find((g) => g.value === variant.gender)?.label}
                        </TableCell>
                        <TableCell className="text-end tabular-figures">
                          {variant.on_hand}
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={variant.unit_cost} />
                        </TableCell>
                        <TableCell className="text-end font-medium">
                          <MoneyDisplay amount={variant.selling_price} />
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
          module="uniforms.item"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can view the catalogue but not change it.
              </CardContent>
            </Card>
          }
        >
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a garment</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="uc-code">Code</Label>
                  <Input
                    id="uc-code"
                    value={productCode}
                    onChange={(event) => setProductCode(event.target.value)}
                    placeholder="SHIRT"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="uc-name">Name</Label>
                  <Input
                    id="uc-name"
                    value={productName}
                    onChange={(event) => setProductName(event.target.value)}
                    placeholder="School Shirt"
                  />
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => createProduct.mutate()}
                  disabled={
                    productCode.trim() === "" ||
                    productName.trim() === "" ||
                    createProduct.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add garment
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a variant</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="uc-vprod">Garment</Label>
                  <Select value={variantProduct} onValueChange={setVariantProduct}>
                    <SelectTrigger id="uc-vprod">
                      <SelectValue placeholder="Choose a garment" />
                    </SelectTrigger>
                    <SelectContent>
                      {products.data?.results.map((product) => (
                        <SelectItem key={product.id} value={String(product.id)}>
                          {product.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="uc-size">Size</Label>
                    <Input
                      id="uc-size"
                      value={size}
                      onChange={(event) => setSize(event.target.value)}
                      placeholder="M"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="uc-colour">Colour</Label>
                    <Input
                      id="uc-colour"
                      value={colour}
                      onChange={(event) => setColour(event.target.value)}
                      placeholder="White"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="uc-style">Style</Label>
                    <Input
                      id="uc-style"
                      value={style}
                      onChange={(event) => setStyle(event.target.value)}
                      placeholder="Optional"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="uc-gender">For</Label>
                    <Select value={gender} onValueChange={setGender}>
                      <SelectTrigger id="uc-gender">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {GENDERS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="uc-cost">Unit cost</Label>
                    <Input
                      id="uc-cost"
                      inputMode="decimal"
                      value={cost}
                      onChange={(event) => setCost(event.target.value)}
                      placeholder="0.00"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="uc-price">Selling price</Label>
                    <Input
                      id="uc-price"
                      inputMode="decimal"
                      value={price}
                      onChange={(event) => setPrice(event.target.value)}
                      placeholder="0.00"
                    />
                  </div>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="uc-reorder">Reorder level</Label>
                  <Input
                    id="uc-reorder"
                    type="number"
                    min={0}
                    value={reorder}
                    onChange={(event) => setReorder(event.target.value)}
                  />
                  <p className="text-xs text-muted-foreground">
                    Cost and price are different numbers. Adding a variant also
                    creates the stock item behind it.
                  </p>
                </div>
                <Button
                  className="w-full"
                  onClick={() => createVariant.mutate()}
                  disabled={
                    variantProduct === "" ||
                    price.trim() === "" ||
                    createVariant.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add variant
                </Button>
              </CardContent>
            </Card>
          </div>
        </PermissionGate>
      </div>
    </>
  );
}
