"use client";

/**
 * Routes and the buses that serve them.
 *
 * ★ The bus count is counted from the assignments — `transport_route.no_of_vehicle`
 * was an `int` written on create and edit that nothing ever reconciled against
 * `vehicle_routes`, and it was displayed only in `user/` and `parent/`, the two
 * controllers with no permission checks.
 *
 * A bus here is a `fleet.Vehicle` from module 12, not a second register with the
 * driver as `varchar(50)` and defaults of the string `'None'`.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, LogOut, Plus } from "lucide-react";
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
import { fleetService } from "@/services/fleet";
import { transportService } from "@/services/transport";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function RoutesPage() {
  const queryClient = useQueryClient();

  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const [fare, setFare] = useState("");
  const [distance, setDistance] = useState("0");

  const [assignRoute, setAssignRoute] = useState("");
  const [assignVehicle, setAssignVehicle] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState("");

  const summary = useQuery({
    queryKey: ["transport", "summary"],
    queryFn: () => transportService.summary(),
  });

  const routes = useQuery({
    queryKey: ["transport", "routes"],
    queryFn: () => transportService.listRoutes({ page_size: 100 }),
  });

  const vehicles = useQuery({
    queryKey: ["fleet", "vehicles"],
    queryFn: () => fleetService.listVehicles({ page_size: 100 }),
  });

  const assignments = useQuery({
    queryKey: ["transport", "assignments"],
    queryFn: () =>
      transportService.listAssignments({ current: "true", page_size: 100 }),
  });

  const createRoute = useMutation({
    mutationFn: () =>
      transportService.createRoute({
        code,
        title,
        fare: fare || "0",
        distance_km: Number(distance) || 0,
      }),
    onSuccess: (route) => {
      toast.success(`${route.title} added.`);
      setCode("");
      setTitle("");
      setFare("");
      void queryClient.invalidateQueries({ queryKey: ["transport"] });
    },
    onError: (error) => toast.error(message(error, "Could not add that route.")),
  });

  const assign = useMutation({
    mutationFn: () =>
      transportService.assignVehicle({
        route: Number(assignRoute),
        vehicle: Number(assignVehicle),
        effective_from: effectiveFrom || undefined,
      }),
    onSuccess: (assignment) => {
      toast.success(
        `${assignment.registration} now serves ${assignment.route_title}.`
      );
      setAssignVehicle("");
      void queryClient.invalidateQueries({ queryKey: ["transport"] });
    },
    onError: (error) => toast.error(message(error, "Could not assign that bus.")),
  });

  const release = useMutation({
    mutationFn: (id: number) => transportService.releaseVehicle(id),
    onSuccess: (assignment) => {
      toast.success(`${assignment.registration} came off on ${assignment.effective_to}.`);
      void queryClient.invalidateQueries({ queryKey: ["transport"] });
    },
    onError: (error) => toast.error(message(error, "Could not release that bus.")),
  });

  const summaryRows = summary.data?.rows ?? [];
  const assignmentRows = assignments.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Routes & Buses"
        description="How many buses serve a route is counted, not stored."
        crumbs={[{ label: "Transport" }, { label: "Routes & Buses" }]}
      />

      <Card className="mb-6">
        <CardHeader className="flex-row items-center justify-between space-y-0">
          <CardTitle className="text-base">Routes</CardTitle>
          <Button variant="outline" size="sm" asChild>
            <a href={transportService.summaryCsvUrl()}>
              <Download className="size-4" aria-hidden /> Export CSV
            </a>
          </Button>
        </CardHeader>
        <CardContent>
          {summary.isLoading ? (
            <TableSkeleton rows={5} columns={6} />
          ) : summary.isError ? (
            <ErrorState
              message="Could not load routes."
              onRetry={() => summary.refetch()}
            />
          ) : summaryRows.length === 0 ? (
            <EmptyState
              title="No routes"
              description="Add a route, then put a bus on it."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table className="financial">
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-24">Code</TableHead>
                    <TableHead>Route</TableHead>
                    <TableHead className="w-24 text-end">Km</TableHead>
                    <TableHead className="w-28 text-end">Fare</TableHead>
                    <TableHead className="w-24 text-end">Riders</TableHead>
                    <TableHead className="w-24 text-end">Buses</TableHead>
                    <TableHead className="text-end">Fare total</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {summaryRows.map((row) => (
                    <TableRow key={row.route}>
                      <TableCell className="tabular-figures font-medium">
                        {row.code}
                      </TableCell>
                      <TableCell>{row.title}</TableCell>
                      <TableCell className="text-end tabular-figures text-muted-foreground">
                        {row.distance_km || "—"}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.fare} />
                      </TableCell>
                      <TableCell className="text-end tabular-figures font-medium">
                        {row.riders}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.vehicles === 0 && row.riders > 0 ? (
                          <Badge variant="outline">none</Badge>
                        ) : (
                          <span className="tabular-figures">{row.vehicles}</span>
                        )}
                      </TableCell>
                      <TableCell className="text-end">
                        <MoneyDisplay amount={row.fare_total} />
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={4}>Total</TableCell>
                    <TableCell className="text-end tabular-figures">
                      {summary.data?.total_riders}
                    </TableCell>
                    <TableCell />
                    <TableCell className="text-end">
                      <MoneyDisplay amount={summary.data?.total_fare} />
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Buses on routes</CardTitle>
          </CardHeader>
          <CardContent>
            {assignments.isLoading ? (
              <TableSkeleton rows={5} columns={4} />
            ) : assignments.isError ? (
              <ErrorState
                message="Could not load bus assignments."
                onRetry={() => assignments.refetch()}
              />
            ) : assignmentRows.length === 0 ? (
              <EmptyState
                title="No buses assigned"
                description="Put a bus on a route to get started."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table className="financial">
                  <TableHeader>
                    <TableRow>
                      <TableHead className="w-36">Bus</TableHead>
                      <TableHead>Route</TableHead>
                      <TableHead className="w-40">Driver</TableHead>
                      <TableHead className="w-28">Since</TableHead>
                      <TableHead className="w-12" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {assignmentRows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell className="tabular-figures font-medium">
                          {row.registration}
                        </TableCell>
                        <TableCell>{row.route_title}</TableCell>
                        <TableCell className="text-muted-foreground">
                          {row.driver_name ?? "—"}
                        </TableCell>
                        <TableCell className="tabular-figures text-muted-foreground">
                          {row.effective_from}
                        </TableCell>
                        <TableCell>
                          <PermissionGate module="transport.vehicle" action="change">
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`Take ${row.registration} off ${row.route_title}`}
                              onClick={() => release.mutate(row.id)}
                              disabled={release.isPending}
                            >
                              <LogOut className="size-4" aria-hidden />
                            </Button>
                          </PermissionGate>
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
            module="transport.route"
            action="add"
            fallback={
              <Card>
                <CardContent className="pt-6 text-sm text-muted-foreground">
                  You can view routes but not change them.
                </CardContent>
              </Card>
            }
          >
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Add a route</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="rt-code">Code</Label>
                  <Input
                    id="rt-code"
                    value={code}
                    onChange={(event) => setCode(event.target.value)}
                    placeholder="MAJ1"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="rt-title">Title</Label>
                  <Input
                    id="rt-title"
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    placeholder="Majuru 1"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-2">
                    <Label htmlFor="rt-fare">Fare per term</Label>
                    <Input
                      id="rt-fare"
                      inputMode="decimal"
                      value={fare}
                      onChange={(event) => setFare(event.target.value)}
                      placeholder="0.00"
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="rt-km">Distance km</Label>
                    <Input
                      id="rt-km"
                      type="number"
                      min={0}
                      value={distance}
                      onChange={(event) => setDistance(event.target.value)}
                    />
                  </div>
                </div>
                <Button
                  className="w-full"
                  variant="outline"
                  onClick={() => createRoute.mutate()}
                  disabled={
                    code.trim() === "" || title.trim() === "" || createRoute.isPending
                  }
                >
                  <Plus className="size-4" aria-hidden /> Add route
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>

          <PermissionGate module="transport.vehicle" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Put a bus on a route</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="rt-aroute">Route</Label>
                  <Select value={assignRoute} onValueChange={setAssignRoute}>
                    <SelectTrigger id="rt-aroute">
                      <SelectValue placeholder="Choose a route" />
                    </SelectTrigger>
                    <SelectContent>
                      {routes.data?.results
                        .filter((route) => route.is_active)
                        .map((route) => (
                          <SelectItem key={route.id} value={String(route.id)}>
                            {route.title}
                          </SelectItem>
                        ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="rt-avehicle">Bus</Label>
                  <Select value={assignVehicle} onValueChange={setAssignVehicle}>
                    <SelectTrigger id="rt-avehicle">
                      <SelectValue placeholder="Choose a vehicle" />
                    </SelectTrigger>
                    <SelectContent>
                      {vehicles.data?.results.map((vehicle) => (
                        <SelectItem key={vehicle.id} value={String(vehicle.id)}>
                          {vehicle.registration}
                          {vehicle.make ? ` · ${vehicle.make}` : ""}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <p className="text-xs text-muted-foreground">
                    The same vehicle whose fuel and repairs are booked to its own
                    cost centre.
                  </p>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="rt-from">From</Label>
                  <Input
                    id="rt-from"
                    type="date"
                    value={effectiveFrom}
                    onChange={(event) => setEffectiveFrom(event.target.value)}
                  />
                </div>
                <Button
                  className="w-full"
                  onClick={() => assign.mutate()}
                  disabled={
                    assignRoute === "" || assignVehicle === "" || assign.isPending
                  }
                >
                  Assign bus
                </Button>
              </CardContent>
            </Card>
          </PermissionGate>
        </div>
      </div>
    </>
  );
}
