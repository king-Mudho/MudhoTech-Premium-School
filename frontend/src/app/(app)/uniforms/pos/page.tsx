"use client";

/**
 * The uniform counter.
 *
 * ★ Every figure on this page comes from the backend. Legacy computed the
 * customer's change in the browser as `$sellingprice - 0` — the price of one
 * item — and never multiplied by the quantity at all. Nothing here does
 * arithmetic on money.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Receipt, Trash2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { learnersService } from "@/services/learners";
import { ApiError } from "@/services/client";
import { uniformsService } from "@/services/uniforms";
import { PAYMENT_METHODS, type UniformSale } from "@/types/uniforms";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function UniformPosPage() {
  const queryClient = useQueryClient();

  const [storeId, setStoreId] = useState("");
  const [learnerId, setLearnerId] = useState("walk-in");
  const [customerName, setCustomerName] = useState("");
  const [sale, setSale] = useState<UniformSale | null>(null);

  const [variantId, setVariantId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [discount, setDiscount] = useState("");

  const [tendered, setTendered] = useState("");
  const [method, setMethod] = useState("cash");
  const [onAccount, setOnAccount] = useState(false);

  const stores = useQuery({
    queryKey: ["inventory", "stores", "active"],
    queryFn: () => inventoryService.listStores({ is_active: true, page_size: 100 }),
  });

  const variants = useQuery({
    queryKey: ["uniforms", "variants", "active"],
    queryFn: () => uniformsService.listVariants({ is_active: true, page_size: 200 }),
  });

  const learners = useQuery({
    queryKey: ["learners", "for-uniforms"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const start = useMutation({
    mutationFn: () =>
      uniformsService.startSale({
        store: Number(storeId),
        learner: learnerId === "walk-in" ? undefined : Number(learnerId),
        customer_name: learnerId === "walk-in" ? customerName : undefined,
      }),
    onSuccess: (created) => {
      setSale(created);
      toast.success(`Sale ${created.number} opened.`);
    },
    onError: (error) => toast.error(message(error, "Could not open the sale.")),
  });

  const addLine = useMutation({
    mutationFn: () =>
      uniformsService.addLine(sale!.id, {
        variant: Number(variantId),
        quantity: Number(quantity),
        discount_amount: discount || undefined,
      }),
    onSuccess: (updated) => {
      setSale(updated);
      setVariantId("");
      setQuantity("1");
      setDiscount("");
    },
    onError: (error) => toast.error(message(error, "Could not add that item.")),
  });

  const removeLine = useMutation({
    mutationFn: (lineId: number) => uniformsService.removeLine(sale!.id, lineId),
    onSuccess: (updated) => setSale(updated),
    onError: (error) => toast.error(message(error, "Could not remove that line.")),
  });

  const complete = useMutation({
    mutationFn: () =>
      uniformsService.completeSale(sale!.id, {
        amount_tendered: tendered || "0",
        payment_method: method,
        on_account: onAccount,
      }),
    onSuccess: (completed) => {
      setSale(completed);
      toast.success(
        `${completed.number} completed. Change $${completed.change_due}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["uniforms"] });
    },
    onError: (error) => toast.error(message(error, "Could not complete the sale.")),
  });

  const discard = useMutation({
    mutationFn: () => uniformsService.discardDraft(sale!.id),
    onSuccess: () => {
      toast.success("Draft discarded.");
      resetCounter();
    },
    onError: (error) => toast.error(message(error, "Could not discard the draft.")),
  });

  function resetCounter() {
    setSale(null);
    setCustomerName("");
    setLearnerId("walk-in");
    setTendered("");
    setOnAccount(false);
    setMethod("cash");
    void queryClient.invalidateQueries({ queryKey: ["uniforms"] });
  }

  const canOpen =
    storeId !== "" && (learnerId !== "walk-in" || customerName.trim() !== "");
  const isDraft = sale?.status === "draft";
  const isCompleted = sale?.status === "completed";

  return (
    <>
      <PageHeader
        title="Point of Sale"
        description="Change is what was tendered less what is owed — never the price of one item."
        crumbs={[{ label: "Uniforms" }, { label: "Point of Sale" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          {!sale ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Open a sale</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-2">
                    <Label htmlFor="pos-store">Store</Label>
                    <Select value={storeId} onValueChange={setStoreId}>
                      <SelectTrigger id="pos-store">
                        <SelectValue placeholder="Choose a store" />
                      </SelectTrigger>
                      <SelectContent>
                        {stores.data?.results.map((store) => (
                          <SelectItem key={store.id} value={String(store.id)}>
                            {store.code} — {store.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="pos-learner">Customer</Label>
                    <Select value={learnerId} onValueChange={setLearnerId}>
                      <SelectTrigger id="pos-learner">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="walk-in">Walk-in (cash)</SelectItem>
                        {learners.data?.results.map((learner) => (
                          <SelectItem key={learner.id} value={String(learner.id)}>
                            {learner.admission_no} — {learner.first_name}{" "}
                            {learner.last_name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                {learnerId === "walk-in" ? (
                  <div className="space-y-2">
                    <Label htmlFor="pos-name">Customer name</Label>
                    <Input
                      id="pos-name"
                      value={customerName}
                      onChange={(event) => setCustomerName(event.target.value)}
                      placeholder="Who is buying"
                    />
                    <p className="text-xs text-muted-foreground">
                      A sale belongs to a learner or to a named walk-in, never to
                      nobody.
                    </p>
                  </div>
                ) : null}

                <PermissionGate
                  module="uniforms.pos"
                  action="add"
                  fallback={
                    <p className="text-sm text-muted-foreground">
                      You do not have permission to open a sale.
                    </p>
                  }
                >
                  <Button
                    onClick={() => start.mutate()}
                    disabled={!canOpen || start.isPending}
                  >
                    <Receipt className="size-4" aria-hidden /> Open sale
                  </Button>
                </PermissionGate>
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader className="flex-row items-center justify-between space-y-0">
                <CardTitle className="text-base">
                  {sale.number}
                  <Badge
                    variant={isCompleted ? "default" : "outline"}
                    className="ms-3 align-middle"
                  >
                    {sale.status_display}
                  </Badge>
                </CardTitle>
                <span className="text-sm text-muted-foreground">
                  {sale.learner_name ?? sale.customer_name} · {sale.store_name}
                </span>
              </CardHeader>
              <CardContent className="space-y-4">
                {isDraft ? (
                  <div className="flex flex-wrap items-end gap-3">
                    <div className="min-w-56 flex-1 space-y-2">
                      <Label htmlFor="pos-variant">Item</Label>
                      <Select value={variantId} onValueChange={setVariantId}>
                        <SelectTrigger id="pos-variant">
                          <SelectValue placeholder="Choose a garment" />
                        </SelectTrigger>
                        <SelectContent>
                          {variants.data?.results.map((variant) => (
                            <SelectItem
                              key={variant.id}
                              value={String(variant.id)}
                              disabled={variant.on_hand === 0}
                            >
                              {variant.label} · ${variant.selling_price} ·{" "}
                              {variant.on_hand} in stock
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="w-24 space-y-2">
                      <Label htmlFor="pos-qty">Qty</Label>
                      <Input
                        id="pos-qty"
                        type="number"
                        min={1}
                        value={quantity}
                        onChange={(event) => setQuantity(event.target.value)}
                      />
                    </div>
                    <div className="w-32 space-y-2">
                      <Label htmlFor="pos-disc">Discount</Label>
                      <Input
                        id="pos-disc"
                        inputMode="decimal"
                        placeholder="0.00"
                        value={discount}
                        onChange={(event) => setDiscount(event.target.value)}
                      />
                    </div>
                    <Button
                      variant="outline"
                      onClick={() => addLine.mutate()}
                      disabled={variantId === "" || addLine.isPending}
                    >
                      <Plus className="size-4" aria-hidden /> Add
                    </Button>
                  </div>
                ) : null}

                {sale.lines.length === 0 ? (
                  <EmptyState
                    title="Nothing in this sale"
                    description="Add a garment to get started."
                  />
                ) : (
                  <div className="overflow-x-auto rounded-md border">
                    <Table className="financial">
                      <TableHeader>
                        <TableRow>
                          <TableHead>Item</TableHead>
                          <TableHead className="w-20 text-end">Qty</TableHead>
                          <TableHead className="w-28 text-end">Price</TableHead>
                          <TableHead className="w-28 text-end">Discount</TableHead>
                          <TableHead className="w-32 text-end">Line total</TableHead>
                          {isDraft ? <TableHead className="w-12" /> : null}
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {sale.lines.map((line) => (
                          <TableRow key={line.id}>
                            <TableCell>
                              {line.variant_label}
                              <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                                {line.item_code}
                              </span>
                            </TableCell>
                            <TableCell className="text-end tabular-figures">
                              {line.quantity}
                            </TableCell>
                            <TableCell className="text-end">
                              <MoneyDisplay amount={line.unit_price} />
                            </TableCell>
                            <TableCell className="text-end">
                              <MoneyDisplay amount={line.discount_amount} />
                            </TableCell>
                            <TableCell className="text-end font-medium">
                              <MoneyDisplay amount={line.line_total} />
                            </TableCell>
                            {isDraft ? (
                              <TableCell>
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  aria-label={`Remove ${line.variant_label}`}
                                  onClick={() => removeLine.mutate(line.id)}
                                >
                                  <Trash2 className="size-4" aria-hidden />
                                </Button>
                              </TableCell>
                            ) : null}
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>

        {/* ------------------------------------------------------ the total */}
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Total</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Subtotal</span>
                <MoneyDisplay amount={sale?.subtotal ?? "0"} />
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Discount</span>
                <MoneyDisplay amount={sale?.discount_total ?? "0"} />
              </div>
              <div className="flex justify-between border-t pt-3 text-base font-medium">
                <span>To pay</span>
                <MoneyDisplay amount={sale?.total ?? "0"} />
              </div>

              {isDraft ? (
                <div className="space-y-3 border-t pt-4">
                  <div className="space-y-2">
                    <Label htmlFor="pos-method">Payment method</Label>
                    <Select value={method} onValueChange={setMethod}>
                      <SelectTrigger id="pos-method">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {PAYMENT_METHODS.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="pos-tendered">Amount tendered</Label>
                    <Input
                      id="pos-tendered"
                      inputMode="decimal"
                      placeholder="0.00"
                      value={tendered}
                      onChange={(event) => setTendered(event.target.value)}
                    />
                  </div>
                  {sale.learner ? (
                    <label className="flex items-center gap-2 text-sm">
                      <Checkbox
                        checked={onAccount}
                        onCheckedChange={(checked) => setOnAccount(checked === true)}
                      />
                      Put the balance on the learner&rsquo;s account
                    </label>
                  ) : null}

                  <PermissionGate
                    module="uniforms.pos"
                    action="change"
                    fallback={
                      <p className="text-xs text-muted-foreground">
                        You can open a sale but not complete one.
                      </p>
                    }
                  >
                    <Button
                      className="w-full"
                      onClick={() => complete.mutate()}
                      disabled={sale.lines.length === 0 || complete.isPending}
                    >
                      Complete sale
                    </Button>
                  </PermissionGate>
                  <Button
                    variant="ghost"
                    className="w-full"
                    onClick={() => discard.mutate()}
                    disabled={discard.isPending}
                  >
                    <X className="size-4" aria-hidden /> Discard draft
                  </Button>
                </div>
              ) : null}

              {isCompleted ? (
                <div className="space-y-3 border-t pt-4">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Tendered</span>
                    <MoneyDisplay amount={sale.amount_tendered} />
                  </div>
                  {/* ★ tendered − total, from the backend. */}
                  <div className="flex justify-between text-base font-medium">
                    <span>Change</span>
                    <MoneyDisplay amount={sale.change_due} />
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">
                      On the learner&rsquo;s account
                    </span>
                    <MoneyDisplay amount={sale.balance} />
                  </div>
                  <Button className="w-full" onClick={resetCounter}>
                    Next customer
                  </Button>
                </div>
              ) : null}
            </CardContent>
          </Card>

          <RecentSales />
        </div>
      </div>
    </>
  );
}

function RecentSales() {
  const sales = useQuery({
    queryKey: ["uniforms", "sales", "recent"],
    queryFn: () =>
      uniformsService.listSales({ status: "completed", page_size: 8, ordering: "-id" }),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Recent sales</CardTitle>
      </CardHeader>
      <CardContent>
        {sales.isLoading ? (
          <TableSkeleton rows={4} columns={2} />
        ) : sales.isError ? (
          <ErrorState
            message="Could not load recent sales."
            onRetry={() => sales.refetch()}
          />
        ) : (sales.data?.results.length ?? 0) === 0 ? (
          <EmptyState title="No sales yet" description="Completed sales appear here." />
        ) : (
          <ul className="space-y-2 text-sm">
            {sales.data?.results.map((row) => (
              <li key={row.id} className="flex items-center justify-between gap-3">
                <span className="truncate">
                  <span className="tabular-figures font-medium">{row.number}</span>
                  <span className="ms-2 text-muted-foreground">
                    {row.learner_name ?? row.customer_name}
                  </span>
                </span>
                <MoneyDisplay amount={row.total} />
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
