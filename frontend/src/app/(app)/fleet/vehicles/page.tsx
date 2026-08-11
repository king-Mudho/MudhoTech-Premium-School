"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
import { VehicleFormDialog } from "@/features/fleet/vehicle-form-dialog";
import { ApiError } from "@/services/client";
import { fleetService } from "@/services/fleet";
import { VEHICLE_STATUS_LABEL } from "@/types/fleet";

export default function VehiclesPage() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("active");

  const filters = { status: status === "all" ? undefined : status, page_size: 100 };

  const vehicles = useQuery({
    queryKey: ["fleet", "vehicles", filters],
    queryFn: () => fleetService.listVehicles(filters),
  });

  const retire = useMutation({
    mutationFn: (id: number) => fleetService.retireVehicle(id),
    onSuccess: (vehicle) => {
      toast.success(`${vehicle.registration} retired. Its cost history is kept.`);
      void queryClient.invalidateQueries({ queryKey: ["fleet"] });
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not retire the vehicle."
      ),
  });

  const rows = vehicles.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Vehicles"
        description="Each vehicle owns a cost centre, so expenses booked against it are found by key — not by matching a registration string."
        crumbs={[{ label: "Fleet" }, { label: "Vehicles" }]}
        actions={
          <PermissionGate module="fleet.vehicle" action="add">
            <VehicleFormDialog />
          </PermissionGate>
        }
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="fl-status">Status</Label>
              <Select value={status} onValueChange={setStatus}>
                <SelectTrigger id="fl-status" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  {Object.entries(VEHICLE_STATUS_LABEL).map(([value, label]) => (
                    <SelectItem key={value} value={value}>
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          {vehicles.isLoading ? (
            <TableSkeleton rows={6} columns={5} />
          ) : vehicles.isError ? (
            <ErrorState
              message="Could not load the fleet."
              onRetry={() => vehicles.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No vehicles"
              description="Add the first vehicle to the fleet."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Registration</TableHead>
                    <TableHead>Vehicle</TableHead>
                    <TableHead className="w-36">Cost centre</TableHead>
                    <TableHead className="w-28">Status</TableHead>
                    <TableHead className="w-28" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((vehicle) => (
                    <TableRow key={vehicle.id}>
                      <TableCell className="tabular-figures font-medium">
                        {vehicle.registration}
                      </TableCell>
                      <TableCell>
                        {[vehicle.make, vehicle.model].filter(Boolean).join(" ") || "—"}
                        {vehicle.driver_name ? (
                          <span className="ms-2 text-xs text-muted-foreground">
                            {vehicle.driver_name}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {vehicle.cost_centre_code}
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={vehicle.status === "active" ? "secondary" : "outline"}
                        >
                          {VEHICLE_STATUS_LABEL[vehicle.status]}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-end">
                        {vehicle.status === "active" ? (
                          <PermissionGate module="fleet.vehicle" action="change">
                            <Button
                              size="sm"
                              variant="ghost"
                              disabled={retire.isPending}
                              onClick={() => retire.mutate(vehicle.id)}
                            >
                              Retire
                            </Button>
                          </PermissionGate>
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
