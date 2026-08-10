"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ApiError } from "@/services/client";
import { fixedAssetsService } from "@/services/fixedassets";

function today() {
  return new Date().toISOString().slice(0, 10);
}

export function RegisterAssetDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [cost, setCost] = useState("");
  const [residual, setResidual] = useState("0");
  const [purchaseDate, setPurchaseDate] = useState(today());
  const [inServiceDate, setInServiceDate] = useState("");
  const [methodId, setMethodId] = useState("");
  const [serial, setSerial] = useState("");
  const [location, setLocation] = useState("");

  const categories = useQuery({
    queryKey: ["fixedassets", "categories"],
    queryFn: () => fixedAssetsService.listCategories({ page_size: 100 }),
    enabled: open,
  });
  const methods = useQuery({
    queryKey: ["fixedassets", "methods"],
    queryFn: () => fixedAssetsService.listMethods({ page_size: 100 }),
    enabled: open,
  });

  const category = categories.data?.results.find(
    (c) => String(c.id) === categoryId
  );

  const create = useMutation({
    mutationFn: () =>
      fixedAssetsService.registerAsset({
        name,
        category: Number(categoryId),
        cost,
        residual_value: residual || "0",
        purchase_date: purchaseDate,
        // Left blank means "in service the day it was bought".
        ...(inServiceDate ? { in_service_date: inServiceDate } : {}),
        ...(methodId ? { method: Number(methodId) } : {}),
        serial_number: serial,
        location,
      }),
    onSuccess: (asset) => {
      toast.success(`${asset.code} added to the register.`);
      void queryClient.invalidateQueries({ queryKey: ["fixedassets"] });
      setOpen(false);
      setName("");
      setCost("");
      setResidual("0");
      setSerial("");
      setLocation("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the asset."
      );
    },
  });

  const canSubmit =
    name.trim() !== "" && categoryId !== "" && cost.trim() !== "" && Number(cost) > 0;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="size-4" aria-hidden /> Add asset
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Add an asset</DialogTitle>
          <DialogDescription>
            The asset code is allocated automatically. Depreciation follows the
            category&apos;s method unless you choose another.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="fa-name">Name</Label>
            <Input
              id="fa-name"
              value={name}
              placeholder="Minibus"
              onChange={(e) => setName(e.target.value)}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="fa-category">Category</Label>
            <Select value={categoryId} onValueChange={setCategoryId}>
              <SelectTrigger id="fa-category">
                <SelectValue placeholder="Select a category" />
              </SelectTrigger>
              <SelectContent>
                {categories.data?.results
                  .filter((c) => c.is_active)
                  .map((c) => (
                    <SelectItem key={c.id} value={String(c.id)}>
                      {c.code} — {c.name}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
            {category && !category.is_postable ? (
              <p className="text-xs text-muted-foreground">
                This category has no ledger accounts set, so the asset will be
                tracked in the register only — nothing will post to the General
                Ledger.
              </p>
            ) : null}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="fa-cost">Cost</Label>
              <Input
                id="fa-cost"
                inputMode="decimal"
                className="tabular-figures"
                value={cost}
                placeholder="0.00"
                onChange={(e) => setCost(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fa-residual">Residual value</Label>
              <Input
                id="fa-residual"
                inputMode="decimal"
                className="tabular-figures"
                value={residual}
                onChange={(e) => setResidual(e.target.value)}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="fa-purchased">Purchased</Label>
              <Input
                id="fa-purchased"
                type="date"
                value={purchaseDate}
                onChange={(e) => setPurchaseDate(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fa-inservice">In service</Label>
              <Input
                id="fa-inservice"
                type="date"
                value={inServiceDate}
                onChange={(e) => setInServiceDate(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                Leave blank to start on the purchase date.
              </p>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="fa-method">Depreciation method</Label>
            <Select value={methodId} onValueChange={setMethodId}>
              <SelectTrigger id="fa-method">
                <SelectValue
                  placeholder={
                    category?.default_method_name
                      ? `Category default — ${category.default_method_name}`
                      : "Category default"
                  }
                />
              </SelectTrigger>
              <SelectContent>
                {methods.data?.results
                  .filter((m) => m.is_active)
                  .map((m) => (
                    <SelectItem key={m.id} value={String(m.id)}>
                      {m.name}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="fa-serial">Serial number</Label>
              <Input
                id="fa-serial"
                value={serial}
                onChange={(e) => setSerial(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="fa-location">Location</Label>
              <Input
                id="fa-location"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              />
            </div>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Adding…" : "Add asset"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
