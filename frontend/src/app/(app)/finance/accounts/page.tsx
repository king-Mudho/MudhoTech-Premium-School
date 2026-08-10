"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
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
import { financeService } from "@/services/finance";
import { ACCOUNT_CLASS_LABEL } from "@/types/finance";

export default function ChartOfAccountsPage() {
  const [search, setSearch] = useState("");
  const [accountClass, setAccountClass] = useState("all");

  const accounts = useQuery({
    queryKey: ["finance", "accounts", search],
    queryFn: () =>
      financeService.listAccounts({ search: search || undefined, page_size: 300 }),
  });

  const rows = (accounts.data?.results ?? []).filter(
    (account) => accountClass === "all" || account.account_class === accountClass
  );

  return (
    <>
      <PageHeader
        title="Chart of Accounts"
        description="One tree with real keys. Only leaf accounts can be posted to — headings exist to total their children."
        crumbs={[{ label: "Finance" }, { label: "Chart of Accounts" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="coa-search">Search</Label>
              <Input
                id="coa-search"
                className="w-64"
                placeholder="Code or name"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="coa-class">Class</Label>
              <Select value={accountClass} onValueChange={setAccountClass}>
                <SelectTrigger id="coa-class" className="w-48">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All classes</SelectItem>
                  {Object.entries(ACCOUNT_CLASS_LABEL).map(([value, label]) => (
                    <SelectItem key={value} value={value}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          {accounts.isLoading ? (
            <TableSkeleton rows={10} columns={5} />
          ) : accounts.isError ? (
            <ErrorState
              message="Could not load the chart of accounts."
              onRetry={() => accounts.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No accounts"
              description="Run `manage.py seed_chart_of_accounts` to create a starting chart."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24">Code</TableHead>
                    <TableHead>Account</TableHead>
                    <TableHead className="w-44">Type</TableHead>
                    <TableHead className="w-28">Normal</TableHead>
                    <TableHead className="w-44">Flags</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((account) => (
                    <TableRow key={account.id}>
                      <TableCell className="tabular-figures font-medium">
                        {account.code}
                      </TableCell>
                      <TableCell
                        className={account.is_postable ? "" : "font-semibold"}
                        style={{ paddingInlineStart: account.parent ? "1.5rem" : undefined }}
                      >
                        {account.name}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {account.type_name}
                      </TableCell>
                      <TableCell className="capitalize text-muted-foreground">
                        {account.normal_balance}
                      </TableCell>
                      <TableCell className="space-x-1">
                        {!account.is_postable ? (
                          <Badge variant="outline">Heading</Badge>
                        ) : null}
                        {account.is_bank_account ? (
                          <Badge variant="secondary">Bank</Badge>
                        ) : account.is_cash_account ? (
                          <Badge variant="secondary">Cash</Badge>
                        ) : null}
                        {!account.is_active ? (
                          <Badge variant="outline">Inactive</Badge>
                        ) : null}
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
