"use client";

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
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
import { fleetService } from "@/services/fleet";
import { COST_CENTRE_KIND_LABEL } from "@/types/fleet";

function yearStart() {
  return `${new Date().getFullYear()}-01-01`;
}

function today() {
  return new Date().toISOString().slice(0, 10);
}

export default function VehicleExpensesPage() {
  const [dateFrom, setDateFrom] = useState(yearStart());
  const [dateTo, setDateTo] = useState(today());
  const [vehicleId, setVehicleId] = useState("all");

  const vehicles = useQuery({
    queryKey: ["fleet", "vehicles"],
    queryFn: () => fleetService.listVehicles({ page_size: 100 }),
  });

  const filters = {
    date_from: dateFrom,
    date_to: dateTo,
    vehicle: vehicleId === "all" ? undefined : vehicleId,
  };

  const expenses = useQuery({
    queryKey: ["fleet", "expenses", filters],
    queryFn: () => fleetService.expenses(filters),
  });

  const analysisFilters = { date_from: dateFrom, date_to: dateTo };
  const analysis = useQuery({
    queryKey: ["fleet", "analysis", analysisFilters],
    queryFn: () => fleetService.analysis(analysisFilters),
  });

  const rows = expenses.data?.rows ?? [];
  const analysisRows = analysis.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Vehicle Expenses"
        description="Spend attributed to each vehicle, straight from the ledger — and only spend that is actually attributed."
        crumbs={[{ label: "Fleet" }, { label: "Expenses" }]}
      />

      <Card className="mb-6">
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="ve-from">From</Label>
              <Input
                id="ve-from"
                type="date"
                className="w-44"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="ve-to">To</Label>
              <Input
                id="ve-to"
                type="date"
                className="w-44"
                value={dateTo}
                onChange={(e) => setDateTo(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="ve-vehicle">Vehicle</Label>
              <Select value={vehicleId} onValueChange={setVehicleId}>
                <SelectTrigger id="ve-vehicle" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All vehicles</SelectItem>
                  {vehicles.data?.results.map((vehicle) => (
                    <SelectItem key={vehicle.id} value={String(vehicle.id)}>
                      {vehicle.registration} — {vehicle.make} {vehicle.model}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button variant="outline" asChild>
              <a href={fleetService.expensesCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {expenses.isLoading ? (
            <TableSkeleton rows={6} columns={5} />
          ) : expenses.isError ? (
            <ErrorState
              message="Could not load vehicle expenses."
              onRetry={() => expenses.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No vehicles"
              description="Add a vehicle to the fleet to start attributing costs to it."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Registration</TableHead>
                    <TableHead>Vehicle</TableHead>
                    <TableHead className="text-end">Spend</TableHead>
                    <TableHead className="text-end">Kilometres</TableHead>
                    <TableHead className="text-end">Cost per km</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.vehicle}>
                      <TableCell className="tabular-figures font-medium">
                        {row.registration}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.description || "—"}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.spend} />
                      </TableCell>
                      <TableCell className="text-end tabular-figures text-muted-foreground">
                        {row.kilometres === null
                          ? "—"
                          : row.kilometres.toLocaleString()}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.cost_per_km === null ? (
                          // Two readings are needed to know a distance. Showing
                          // zero would make this look impossibly cheap.
                          <span className="text-xs text-muted-foreground">
                            No readings
                          </span>
                        ) : (
                          <MoneyDisplay amount={row.cost_per_km} decimals={4} />
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={2}>Total attributed spend</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={expenses.data?.total} />
                    </TableCell>
                    <TableCell colSpan={2} />
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <CardTitle className="text-base">All cost centres</CardTitle>
          <Button variant="outline" size="sm" asChild>
            <a href={fleetService.analysisCsvUrl(analysisFilters)}>
              <Download className="size-4" aria-hidden /> Export
            </a>
          </Button>
        </CardHeader>
        <CardContent>
          {analysis.isLoading ? (
            <TableSkeleton rows={5} columns={4} />
          ) : analysis.isError ? (
            <ErrorState
              message="Could not load cost centre analysis."
              onRetry={() => analysis.refetch()}
            />
          ) : analysisRows.length === 0 ? (
            <EmptyState
              title="Nothing attributed"
              description="Postings carry a cost centre only when one is chosen — most do not."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-36">Code</TableHead>
                    <TableHead>Cost centre</TableHead>
                    <TableHead className="w-32">Kind</TableHead>
                    <TableHead className="text-end">Net</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {analysisRows.map((row) => (
                    <TableRow key={row.cost_centre}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {COST_CENTRE_KIND_LABEL[row.kind] ?? row.kind}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.net} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={3}>Total</TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={analysis.data?.total_net} />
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
