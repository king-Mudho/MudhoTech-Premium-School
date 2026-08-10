"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Star } from "lucide-react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/services/client";
import { currencyService } from "@/services/currency";
import { CurrencyFormDialog } from "@/features/currency/currency-form-dialog";

export default function CurrenciesPage() {
  const queryClient = useQueryClient();

  const currencies = useQuery({
    queryKey: ["currency", "currencies"],
    queryFn: () => currencyService.listCurrencies({ page_size: 100 }),
  });

  const setBase = useMutation({
    mutationFn: (id: number) => currencyService.setBaseCurrency(id),
    onSuccess: (currency) => {
      toast.success(`${currency.code} is now the base currency.`);
      void queryClient.invalidateQueries({ queryKey: ["currency"] });
    },
    onError: (error) => {
      // The server blocks this once rates exist, because every rate is quoted
      // against the base. Surface its reason rather than a generic failure.
      toast.error(
        error instanceof ApiError
          ? error.message
          : "Could not change the base currency."
      );
    },
  });

  const rows = currencies.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Currencies"
        description="The single currency master. One currency is the base; every exchange rate is quoted against it."
        crumbs={[{ label: "Settings" }, { label: "Currencies" }]}
        actions={
          <PermissionGate module="administration.currency" action="add">
            <CurrencyFormDialog />
          </PermissionGate>
        }
      />

      <Card>
        <CardContent className="pt-6">
          {currencies.isLoading ? (
            <TableSkeleton rows={4} columns={5} />
          ) : currencies.isError ? (
            <ErrorState
              message="Could not load currencies."
              onRetry={() => currencies.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No currencies"
              description="Add the currency the school quotes its fees in, and mark it as the base."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24">Code</TableHead>
                    <TableHead>Name</TableHead>
                    <TableHead className="w-20">Symbol</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="w-48 text-end">Base currency</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((currency) => (
                    <TableRow key={currency.id}>
                      <TableCell className="tabular-figures font-medium">
                        {currency.code}
                      </TableCell>
                      <TableCell>{currency.name}</TableCell>
                      <TableCell>{currency.symbol}</TableCell>
                      <TableCell>
                        <Badge variant={currency.is_active ? "secondary" : "outline"}>
                          {currency.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end">
                        {currency.is_base ? (
                          <Badge className="gap-1">
                            <Star className="size-3" aria-hidden /> Base
                          </Badge>
                        ) : (
                          <PermissionGate
                            module="administration.currency"
                            action="change"
                          >
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={setBase.isPending || !currency.is_active}
                              onClick={() => setBase.mutate(currency.id)}
                            >
                              Make base
                            </Button>
                          </PermissionGate>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          <p className="mt-4 text-sm text-muted-foreground">
            Changing the base currency is refused once any exchange rate exists —
            rates are quoted against the base, so moving it would silently
            reinterpret every one of them.
          </p>
        </CardContent>
      </Card>
    </>
  );
}
