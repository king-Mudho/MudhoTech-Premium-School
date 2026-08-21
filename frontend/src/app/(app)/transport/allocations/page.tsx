"use client";

/**
 * Putting a learner on a route, moving them, and charging the fare.
 *
 * ★ MKS kept the rider on the learner — `students.vehroute_id int(11)`, set to
 * `0` when blank — pointing at a *bus* rather than a route, and billed the fare
 * through a parallel fee table with three `float(10,2)` money columns.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, Receipt, LogOut } from "lucide-react";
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
import { settingsService } from "@/services/settings";
import { transportService } from "@/services/transport";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function TransportAllocationsPage() {
  const queryClient = useQueryClient();

  const [current, setCurrent] = useState("true");
  const [routeFilter, setRouteFilter] = useState("all");

  const [learnerId, setLearnerId] = useState("");
  const [routeId, setRouteId] = useState("");
  const [yearId, setYearId] = useState("");
  const [startedOn, setStartedOn] = useState("");
  const [pickupPoint, setPickupPoint] = useState("");

  const [chargeRoute, setChargeRoute] = useState("");
  const [chargeTerm, setChargeTerm] = useState("");

  const routes = useQuery({
    queryKey: ["transport", "routes"],
    queryFn: () => transportService.listRoutes({ page_size: 100 }),
  });

  const learners = useQuery({
    queryKey: ["learners", "for-transport"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });

  const years = useQuery({
    queryKey: ["settings", "academic-years"],
    queryFn: () => settingsService.listAcademicYears({ page_size: 50 }),
  });

  const terms = useQuery({
    queryKey: ["settings", "terms"],
    queryFn: () => settingsService.listTerms({ page_size: 50 }),
  });

  const filters = {
    current: current === "all" ? undefined : current,
    route: routeFilter === "all" ? undefined : routeFilter,
    page_size: 50,
  };

  const allocations = useQuery({
    queryKey: ["transport", "allocations", filters],
    queryFn: () => transportService.listAllocations(filters),
  });

  const allocate = useMutation({
    mutationFn: () =>
      transportService.allocate({
        learner: Number(learnerId),
        route: Number(routeId),
        academic_year: Number(yearId),
        started_on: startedOn || undefined,
        pickup_point: pickupPoint || undefined,
      }),
    onSuccess: (allocation) => {
      toast.success(
        `${allocation.learner_name} is on ${allocation.route_title} at $${allocation.fare}.`
      );
      setLearnerId("");
      setPickupPoint("");
      void queryClient.invalidateQueries({ queryKey: ["transport"] });
    },
    onError: (error) => toast.error(message(error, "Could not allocate that route.")),
  });

  const endRide = useMutation({
    mutationFn: (id: number) => transportService.endRide(id),
    onSuccess: (allocation) => {
      toast.success(`Ride ended on ${allocation.ended_on}.`);
      void queryClient.invalidateQueries({ queryKey: ["transport"] });
    },
    onError: (error) => toast.error(message(error, "Could not end that ride.")),
  });

  const charge = useMutation({
    mutationFn: (id: number) =>
      transportService.charge(id, { term: Number(chargeTerm) }),
    onSuccess: (result) => {
      toast.success(`$${result.amount} added to ${result.invoice_number}.`);
      void queryClient.invalidateQueries({ queryKey: ["transport"] });
    },
    onError: (error) => toast.error(message(error, "Could not charge that fare.")),
  });

  const chargeWholeRoute = useMutation({
    mutationFn: () =>
      transportService.chargeRoute({
        route: Number(chargeRoute),
        term: Number(chargeTerm),
      }),
    onSuccess: (result) => {
      if (result.skipped.length > 0) {
        toast.warning(
          `${result.charged} charged, ${result.skipped.length} skipped — ${result.skipped[0].reason}`
        );
      } else {
        toast.success(`${result.charged} rider(s) charged.`);
      }
      void queryClient.invalidateQueries({ queryKey: ["transport"] });
    },
    onError: (error) => toast.error(message(error, "Could not charge that route.")),
  });

  const rows = allocations.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Route Allocations"
        description="A learner rides a route between two dates — and the fare lands on their fee invoice, not a second ledger."
        crumbs={[{ label: "Transport" }, { label: "Allocations" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            <div className="flex flex-wrap items-end gap-3">
              <div className="space-y-2">
                <Label htmlFor="ta-current">Show</Label>
                <Select value={current} onValueChange={setCurrent}>
                  <SelectTrigger id="ta-current" className="w-44">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="true">Riding now</SelectItem>
                    <SelectItem value="false">Ended</SelectItem>
                    <SelectItem value="all">All</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="ta-route">Route</Label>
                <Select value={routeFilter} onValueChange={setRouteFilter}>
                  <SelectTrigger id="ta-route" className="w-56">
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
            </div>

            {allocations.isLoading ? (
              <TableSkeleton rows={8} columns={6} />
            ) : allocations.isError ? (
              <ErrorState
                message="Could not load allocations."
                onRetry={() => allocations.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="No allocations"
                description="Nothing matches this filter."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead>Learner</TableHead>
                      <TableHead className="w-40">Route</TableHead>
                      <TableHead className="w-28 text-end">Fare</TableHead>
                      <TableHead className="w-28">Since</TableHead>
                      <TableHead className="w-36">Charged</TableHead>
                      <TableHead className="w-24" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          {row.learner_name}
                          <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                            {row.admission_no}
                          </span>
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.route_title}
                        </TableCell>
                        <TableCell className="text-end">
                          <MoneyDisplay amount={row.fare} />
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.is_current ? (
                            row.started_on
                          ) : (
                            <Badge variant="outline">
                              ended {row.ended_on}
                            </Badge>
                          )}
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {row.charges.length > 0
                            ? row.charges.map((c) => c.term_name).join(", ")
                            : "—"}
                        </TableCell>
                        <TableCell>
                          {row.is_current ? (
                            <div className="flex gap-1">
                              <PermissionGate
                                module="transport.allocation"
                                action="approve"
                              >
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  aria-label={`Charge ${row.learner_name}'s fare`}
                                  disabled={chargeTerm === "" || charge.isPending}
                                  onClick={() => charge.mutate(row.id)}
                                >
                                  <Receipt className="size-4" aria-hidden />
                                </Button>
                              </PermissionGate>
                              <PermissionGate
                                module="transport.allocation"
                                action="change"
                              >
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  aria-label={`End ${row.learner_name}'s ride`}
                                  onClick={() => endRide.mutate(row.id)}
                                  disabled={endRide.isPending}
                                >
                                  <LogOut className="size-4" aria-hidden />
                                </Button>
                              </PermissionGate>
                            </div>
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

        <div className="space-y-6">
          <PermissionGate
            module="transport.allocation"
            action="add"
            fallback={
              <Card>
                <CardContent className="pt-6 text-sm text-muted-foreground">
                  You can view allocations but not change them.
                </CardContent>
              </Card>
            }
          >
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Put a learner on a route</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="ta-learner">Learner</Label>
                  <Select value={learnerId} onValueChange={setLearnerId}>
                    <SelectTrigger id="ta-learner">
                      <SelectValue placeholder="Choose a learner" />
                    </SelectTrigger>
                    <SelectContent>
                      {learners.data?.results.map((learner) => (
                        <SelectItem key={learner.id} value={String(learner.id)}>
                          {learner.admission_no} — {learner.first_name}{" "}
                          {learner.last_name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ta-newroute">Route</Label>
                  <Select value={routeId} onValueChange={setRouteId}>
                    <SelectTrigger id="ta-newroute">
                      <SelectValue placeholder="Choose a route" />
                    </SelectTrigger>
                    <SelectContent>
                      {routes.data?.results
                        .filter((route) => route.is_active)
                        .map((route) => (
                          <SelectItem key={route.id} value={String(route.id)}>
                            {route.title} · ${route.fare}
                          </SelectItem>
                        ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    The fare is copied now, so a later change cannot restate it.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ta-year">Academic year</Label>
                  <Select value={yearId} onValueChange={setYearId}>
                    <SelectTrigger id="ta-year">
                      <SelectValue placeholder="Choose a year" />
                    </SelectTrigger>
                    <SelectContent>
                      {years.data?.results.map((year) => (
                        <SelectItem key={year.id} value={String(year.id)}>
                          {year.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ta-pickup">Pickup point</Label>
                  <Input
                    id="ta-pickup"
                    value={pickupPoint}
                    onChange={(event) => setPickupPoint(event.target.value)}
                    placeholder="Optional"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ta-start">From</Label>
                  <Input
                    id="ta-start"
                    type="date"
                    value={startedOn}
                    onChange={(event) => setStartedOn(event.target.value)}
                  />
                </div>
                <Button
                  className="w-full"
                  onClick={() => allocate.mutate()}
                  disabled={
                    learnerId === "" ||
                    routeId === "" ||
                    yearId === "" ||
                    allocate.isPending
                  }
                >
                  Allocate
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>

          <PermissionGate module="transport.allocation" action="approve">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Charge the term&rsquo;s fare</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="ta-term">Term</Label>
                  <Select value={chargeTerm} onValueChange={setChargeTerm}>
                    <SelectTrigger id="ta-term">
                      <SelectValue placeholder="Choose a term" />
                    </SelectTrigger>
                    <SelectContent>
                      {terms.data?.results.map((term) => (
                        <SelectItem key={term.id} value={String(term.id)}>
                          {term.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    Adds a line to the learner&rsquo;s existing fee invoice. One
                    balance, one ledger.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="ta-croute">Whole route</Label>
                  <Select value={chargeRoute} onValueChange={setChargeRoute}>
                    <SelectTrigger id="ta-croute">
                      <SelectValue placeholder="Choose a route" />
                    </SelectTrigger>
                    <SelectContent>
                      {routes.data?.results.map((route) => (
                        <SelectItem key={route.id} value={String(route.id)}>
                          {route.title} · {route.rider_count} rider(s)
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => chargeWholeRoute.mutate()}
                  disabled={
                    chargeRoute === "" ||
                    chargeTerm === "" ||
                    chargeWholeRoute.isPending
                  }
                >
                  <ArrowRightLeft className="size-4" aria-hidden /> Charge route
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>
        </div>
      </div>
    </>
  );
}
