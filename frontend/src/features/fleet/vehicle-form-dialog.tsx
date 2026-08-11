"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { fleetService } from "@/services/fleet";

export function VehicleFormDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [registration, setRegistration] = useState("");
  const [make, setMake] = useState("");
  const [model, setModel] = useState("");
  const [year, setYear] = useState("");
  const [capacity, setCapacity] = useState("");

  const create = useMutation({
    mutationFn: () =>
      fleetService.registerVehicle({
        registration,
        make,
        model,
        ...(year ? { manufacture_year: Number(year) } : {}),
        ...(capacity ? { capacity: Number(capacity) } : {}),
      }),
    onSuccess: (vehicle) => {
      toast.success(
        `${vehicle.registration} added, with cost centre ${vehicle.cost_centre_code}.`
      );
      void queryClient.invalidateQueries({ queryKey: ["fleet"] });
      setOpen(false);
      setRegistration("");
      setMake("");
      setModel("");
      setYear("");
      setCapacity("");
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the vehicle."
      ),
  });

  const canSubmit = registration.trim().length >= 3;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="size-4" aria-hidden /> Add vehicle
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a vehicle</DialogTitle>
          <DialogDescription>
            A cost centre is created with the vehicle. That is what lets its
            running costs be reported.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="fl-reg">Registration</Label>
            <Input
              id="fl-reg"
              value={registration}
              placeholder="ABC1234"
              onChange={(e) => setRegistration(e.target.value.toUpperCase())}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="fl-make">Make</Label>
              <Input
                id="fl-make"
                value={make}
                placeholder="Toyota"
                onChange={(e) => setMake(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fl-model">Model</Label>
              <Input
                id="fl-model"
                value={model}
                placeholder="Coaster"
                onChange={(e) => setModel(e.target.value)}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="fl-year">Year</Label>
              <Input
                id="fl-year"
                type="number"
                min={1900}
                max={2100}
                value={year}
                onChange={(e) => setYear(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fl-capacity">Seats</Label>
              <Input
                id="fl-capacity"
                type="number"
                min={1}
                value={capacity}
                onChange={(e) => setCapacity(e.target.value)}
              />
            </div>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Adding…" : "Add vehicle"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
