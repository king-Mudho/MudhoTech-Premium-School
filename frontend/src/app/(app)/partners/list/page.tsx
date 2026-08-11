"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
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
import { PartnerFormDialog } from "@/features/partners/partner-form-dialog";
import { partnersService } from "@/services/partners";

export default function PartnersPage() {
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("all");

  const filters = {
    search: search || undefined,
    is_customer: role === "customer" ? true : undefined,
    is_supplier: role === "supplier" ? true : undefined,
    page_size: 100,
  };

  const partners = useQuery({
    queryKey: ["partners", "list", filters],
    queryFn: () => partnersService.listPartners(filters),
  });

  const rows = partners.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Customers & Suppliers"
        description="One register for both. A party that buys and sells has a single record — and a single statement."
        crumbs={[{ label: "Partners" }]}
        actions={
          <PermissionGate module="partners.customer" action="add">
            <PartnerFormDialog />
          </PermissionGate>
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="pt-search">Search</Label>
              <Input
                id="pt-search"
                className="w-64"
                placeholder="Name, code, email or phone"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="pt-role">Role</Label>
              <Select value={role} onValueChange={setRole}>
                <SelectTrigger id="pt-role" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="customer">Customers</SelectItem>
                  <SelectItem value="supplier">Suppliers</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {partners.isLoading ? (
            <TableSkeleton rows={8} columns={5} />
          ) : partners.isError ? (
            <ErrorState
              message="Could not load partners."
              onRetry={() => partners.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No partners"
              description="Add the first customer or supplier."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24">Code</TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead className="w-40">Role</TableHead>
                    <TableHead className="w-28 text-end">Terms</TableHead>
                    <TableHead className="w-56">Contact</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((partner) => (
                    <TableRow key={partner.id}>
                      <TableCell className="tabular-figures font-medium">
                        {partner.code}
                      </TableCell>
                      <TableCell>
                        {partner.name}
                        {!partner.is_active ? (
                          <Badge variant="outline" className="ms-2">
                            Inactive
                          </Badge>
                        ) : null}
                      </TableCell>
                      <TableCell className="space-x-1">
                        {partner.is_customer ? (
                          <Badge variant="secondary">Customer</Badge>
                        ) : null}
                        {partner.is_supplier ? (
                          <Badge variant="secondary">Supplier</Badge>
                        ) : null}
                      </TableCell>
                      <TableCell className="tabular-figures text-end text-muted-foreground">
                        {partner.payment_terms_days} days
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {partner.email || partner.phone || "—"}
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
