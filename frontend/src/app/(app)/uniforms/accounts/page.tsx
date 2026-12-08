"use client";

/**
 * Uniform accounts — receipting and the learner's statement.
 *
 * ★ Legacy's `uniformstatement` stored `debit`, `credit` and `balance` as
 * `decimal(10,0)`: a statement that could not express cents. And a receipt was
 * folded straight in as a row, so it could not say which sale it settled.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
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
import { learnersService } from "@/services/learners";
import { uniformsService } from "@/services/uniforms";
import { PAYMENT_METHODS } from "@/types/uniforms";

export default function UniformAccountsPage() {
  const queryClient = useQueryClient();

  const [learnerId, setLearnerId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("cash");
  const [reference, setReference] = useState("");
  const [allocateTo, setAllocateTo] = useState("none");

  const learners = useQuery({
    queryKey: ["learners", "for-uniforms"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const statement = useQuery({
    queryKey: ["uniforms", "statement", learnerId, dateFrom, dateTo],
    queryFn: () =>
      uniformsService.statement(Number(learnerId), {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      }),
    enabled: learnerId !== "",
  });

  /** Sales with something still owed — what a receipt can be applied to. */
  const openSales = useQuery({
    queryKey: ["uniforms", "sales", "open", learnerId],
    queryFn: () =>
      uniformsService.listSales({
        learner: learnerId,
        status: "completed",
        page_size: 50,
      }),
    enabled: learnerId !== "",
  });

  const outstanding =
    openSales.data?.results.filter((sale) => Number(sale.balance) > 0) ?? [];

  const receive = useMutation({
    mutationFn: () =>
      uniformsService.receivePayment({
        learner: Number(learnerId),
        amount,
        method,
        reference: reference || undefined,
        allocations:
          allocateTo === "none"
            ? undefined
            : [{ sale: Number(allocateTo), amount }],
      }),
    onSuccess: (payment) => {
      toast.success(`Receipt ${payment.number} recorded.`);
      setAmount("");
      setReference("");
      setAllocateTo("none");
      void queryClient.invalidateQueries({ queryKey: ["uniforms"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not record the receipt."
      ),
  });

  const rows = statement.data?.rows ?? [];
  const opening = Number(statement.data?.opening_balance ?? 0);

  return (
    <>
      <PageHeader
        title="Uniform Accounts"
        description="What a learner owes the shop, and what has been received against it."
        crumbs={[{ label: "Uniforms" }, { label: "Accounts" }]}
      />

      <Card className="mb-6">
        <CardContent className="flex flex-wrap items-end gap-3 pt-6">
          <div className="space-y-2">
            <Label htmlFor="ua-learner">Learner</Label>
            <Select value={learnerId} onValueChange={setLearnerId}>
              <SelectTrigger id="ua-learner" className="w-72">
                <SelectValue placeholder="Choose a learner" />
              </SelectTrigger>
              <SelectContent>
                {learners.data?.results.map((learner) => (
                  <SelectItem key={learner.id} value={String(learner.id)}>
                    {learner.admission_no} — {learner.first_name} {learner.last_name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="ua-from">From</Label>
            <Input
              id="ua-from"
              type="date"
              value={dateFrom}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ua-to">To</Label>
            <Input
              id="ua-to"
              type="date"
              value={dateTo}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </div>
          {learnerId ? (
            <Button variant="outline" asChild>
              <a
                href={uniformsService.statementCsvUrl(Number(learnerId), {
                  date_from: dateFrom || undefined,
                  date_to: dateTo || undefined,
                })}
              >
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          ) : null}
        </CardContent>
      </Card>

      {learnerId === "" ? (
        <EmptyState
          title="Choose a learner"
          description="A uniform account belongs to a learner."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Statement</CardTitle>
            </CardHeader>
            <CardContent>
              {statement.isLoading ? (
                <TableSkeleton rows={6} columns={5} />
              ) : statement.isError ? (
                <ErrorState
                  message="Could not load the statement."
                  onRetry={() => statement.refetch()}
                />
              ) : rows.length === 0 && opening === 0 ? (
                <EmptyState
                  title="Nothing on this account"
                  description="No uniform sales or receipts in this period."
                />
              ) : (
                <div className="overflow-x-auto rounded-md border">
                  <Table className="financial">
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-28">Date</TableHead>
                        <TableHead className="w-28">Reference</TableHead>
                        <TableHead>Description</TableHead>
                        <TableHead className="w-32 text-end">Amount</TableHead>
                        <TableHead className="w-32 text-end">Balance</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {dateFrom ? (
                        <TableRow>
                          <TableCell colSpan={4} className="text-muted-foreground">
                            Opening balance (owed before {dateFrom})
                          </TableCell>
                          <TableCell className="text-end font-medium">
                            <MoneyDisplay amount={statement.data?.opening_balance} />
                          </TableCell>
                        </TableRow>
                      ) : null}
                      {rows.map((row) => (
                        <TableRow key={`${row.kind}-${row.reference}`}>
                          <TableCell className="tabular-figures">{row.date}</TableCell>
                          <TableCell className="tabular-figures">
                            {row.reference}
                          </TableCell>
                          <TableCell>
                            <Badge variant="outline" className="me-2">
                              {row.kind === "sale" ? "Sale" : "Receipt"}
                            </Badge>
                            <span className="text-muted-foreground">
                              {row.description}
                            </span>
                          </TableCell>
                          <TableCell className="text-end">
                            <MoneyDisplay amount={row.amount} />
                          </TableCell>
                          <TableCell className="text-end font-medium">
                            <MoneyDisplay amount={row.balance} />
                          </TableCell>
                        </TableRow>
                      ))}
                      <TableRow className="border-t-2 font-medium">
                        <TableCell colSpan={4}>Closing balance</TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={statement.data?.closing_balance} />
                        </TableCell>
                      </TableRow>
                    </TableBody>
                  </Table>
                </div>
              )}
            </CardContent>
          </Card>

          <PermissionGate module="uniforms.receipting" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Receive a payment</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="ua-amount">Amount</Label>
                  <Input
                    id="ua-amount"
                    inputMode="decimal"
                    placeholder="0.00"
                    value={amount}
                    onChange={(event) => setAmount(event.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ua-method">Method</Label>
                  <Select value={method} onValueChange={setMethod}>
                    <SelectTrigger id="ua-method">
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
                  <Label htmlFor="ua-ref">Reference</Label>
                  <Input
                    id="ua-ref"
                    value={reference}
                    onChange={(event) => setReference(event.target.value)}
                    placeholder="Optional"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ua-alloc">Apply to</Label>
                  <Select value={allocateTo} onValueChange={setAllocateTo}>
                    <SelectTrigger id="ua-alloc">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">Leave unallocated</SelectItem>
                      {outstanding.map((sale) => (
                        <SelectItem key={sale.id} value={String(sale.id)}>
                          {sale.number} — ${sale.balance} outstanding
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    A receipt says which sale it settled.
                  </p>
                </div>
                <Button
                  className="w-full"
                  onClick={() => receive.mutate()}
                  disabled={amount.trim() === "" || receive.isPending}
                >
                  Record receipt
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>
        </div>
      )}
    </>
  );
}
