"use client";

/**
 * The transport roll.
 *
 * ★ In MKS this and `printTransportReport()` were the only two methods in
 * `admin/Route.php` with no permission check — and the first is
 * `admin/Hostelroom.php`'s method copy-pasted, still titled "Student Hostel
 * Details". It selected both parents' names and phone numbers, the learner's
 * mobile and the driver's contact, and the class-teacher narrowing beside it
 * was commented out.
 *
 * Here the page needs `transport.report`, and "Only my classes" is that
 * narrowing — restored, and applied by the backend.
 */

import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { MoneyDisplay } from "@/components/shared/money";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { transportService } from "@/services/transport";

export default function TransportRollPage() {
  const [routeId, setRouteId] = useState("all");
  const [asOf, setAsOf] = useState("");
  const [mineOnly, setMineOnly] = useState(false);

  const routes = useQuery({
    queryKey: ["transport", "routes"],
    queryFn: () => transportService.listRoutes({ page_size: 100 }),
  });

  const filters = {
    route: routeId === "all" ? undefined : routeId,
    as_of: asOf || undefined,
    mine: mineOnly ? "true" : undefined,
  };

  const roll = useQuery({
    queryKey: ["transport", "roll", filters],
    queryFn: () => transportService.roll(filters),
  });

  const rows = roll.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Transport Roll"
        description="Who is on a bus right now, derived from the allocation dates."
        crumbs={[{ label: "Transport" }, { label: "Transport Roll" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="tr-route">Route</Label>
              <Select value={routeId} onValueChange={setRouteId}>
                <SelectTrigger id="tr-route" className="w-56">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All routes</SelectItem>
                  {routes.data?.results.map((route) => (
                    <SelectItem key={route.id} value={String(route.id)}>
                      {route.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="tr-asof">As at</Label>
              <Input
                id="tr-asof"
                type="date"
                value={asOf}
                onChange={(event) => setAsOf(event.target.value)}
              />
            </div>
            <label className="flex h-9 items-center gap-2 text-sm">
              <Checkbox
                checked={mineOnly}
                onCheckedChange={(checked) => setMineOnly(checked === true)}
              />
              Only my classes
            </label>
            <Button variant="outline" asChild>
              <a href={transportService.rollCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {roll.isLoading ? (
            <TableSkeleton rows={8} columns={6} />
          ) : roll.isError ? (
            <ErrorState
              message="Could not load the transport roll."
              onRetry={() => roll.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No riders"
              description={
                mineOnly
                  ? "None of the learners in your classes ride a bus."
                  : "Nobody is on a route for this filter."
              }
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Admission no</TableHead>
                    <TableHead>Learner</TableHead>
                    <TableHead className="w-44">Route</TableHead>
                    <TableHead className="w-40">Pickup</TableHead>
                    <TableHead className="w-32">Bus</TableHead>
                    <TableHead className="w-28">Since</TableHead>
                    <TableHead className="text-end">Fare</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.allocation}>
                      <TableCell className="tabular-figures font-medium">
                        {row.admission_no}
                      </TableCell>
                      <TableCell>{row.name}</TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.route}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.pickup_point || "—"}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.vehicles || "—"}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.started_on}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.fare} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={6}>
                      {roll.data?.total_riders} rider
                      {roll.data?.total_riders === 1 ? "" : "s"}
                    </TableCell>
                    <TableCell className="text-end">
                      <MoneyDisplay amount={roll.data?.total_fare} />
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
