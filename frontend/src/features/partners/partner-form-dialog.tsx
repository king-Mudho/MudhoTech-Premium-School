"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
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
import { partnersService } from "@/services/partners";

export function PartnerFormDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [isCustomer, setIsCustomer] = useState(true);
  const [isSupplier, setIsSupplier] = useState(false);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [terms, setTerms] = useState("30");

  const create = useMutation({
    mutationFn: () =>
      partnersService.createPartner({
        name: name.trim(),
        is_customer: isCustomer,
        is_supplier: isSupplier,
        email,
        phone,
        payment_terms_days: Number(terms),
      }),
    onSuccess: (partner) => {
      toast.success(`${partner.code} — ${partner.name} added.`);
      void queryClient.invalidateQueries({ queryKey: ["partners"] });
      setOpen(false);
      setName("");
      setEmail("");
      setPhone("");
    },
    onError: (error) =>
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the partner."
      ),
  });

  // A party must trade in at least one direction — the same rule the database
  // enforces. Legacy needed two separate records to express "both".
  const canSubmit = name.trim() !== "" && (isCustomer || isSupplier);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="size-4" aria-hidden /> Add partner
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Add a customer or supplier</DialogTitle>
          <DialogDescription>
            One record covers both directions. Tick both if the party buys from
            and sells to the school.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="pt-name">Name</Label>
            <Input
              id="pt-name"
              value={name}
              placeholder="Moyo Stationers"
              onChange={(e) => setName(e.target.value)}
            />
          </div>

          <div className="flex gap-6">
            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={isCustomer}
                onCheckedChange={(c) => setIsCustomer(c === true)}
              />
              Customer
            </label>
            <label className="flex items-center gap-2 text-sm">
              <Checkbox
                checked={isSupplier}
                onCheckedChange={(c) => setIsSupplier(c === true)}
              />
              Supplier
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="pt-email">Email</Label>
              <Input
                id="pt-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="pt-phone">Phone</Label>
              <Input
                id="pt-phone"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="pt-terms">Payment terms (days)</Label>
            <Input
              id="pt-terms"
              type="number"
              min={0}
              className="w-32"
              value={terms}
              onChange={(e) => setTerms(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              Sets the due date on every invoice. Legacy had no due date at all.
            </p>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || create.isPending} onClick={() => create.mutate()}>
            {create.isPending ? "Adding…" : "Add partner"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
