"use client";

/**
 * Fee types — the chargeable items (Tuition, Levy, Boarding …).
 *
 * Legacy `feetype`. A fee type carries no price: the price lives on a fee
 * structure line, so the same item can cost different amounts in different
 * terms or classes without rewriting history.
 */

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Tags } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError } from "@/services/client";
import { billingService } from "@/services/billing";

export function ManageFeeTypesDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");

  const feeTypes = useQuery({
    queryKey: ["billing", "fee-types"],
    queryFn: () => billingService.listFeeTypes({ page_size: 200 }),
    enabled: open,
  });

  const create = useMutation({
    mutationFn: () =>
      billingService.createFeeType({
        name: name.trim(),
        code: code.trim() || undefined,
      }),
    onSuccess: (feeType) => {
      toast.success(`${feeType.name} added.`);
      void queryClient.invalidateQueries({ queryKey: ["billing", "fee-types"] });
      setName("");
      setCode("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not add the fee type."
      );
    },
  });

  const rows = feeTypes.data?.results ?? [];

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          <Tags className="size-4" aria-hidden /> Fee types
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Fee types</DialogTitle>
          <DialogDescription>
            The chargeable items. Prices are set per structure, not here.
          </DialogDescription>
        </DialogHeader>

        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (name.trim()) create.mutate();
          }}
        >
          <div className="flex-1 space-y-1">
            <Label htmlFor="ft-name">Name</Label>
            <Input
              id="ft-name"
              placeholder="e.g. Tuition"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <div className="w-28 space-y-1">
            <Label htmlFor="ft-code">Code</Label>
            <Input
              id="ft-code"
              placeholder="TUI"
              value={code}
              onChange={(event) => setCode(event.target.value)}
            />
          </div>
          <Button type="submit" disabled={!name.trim() || create.isPending}>
            Add
          </Button>
        </form>

        <div className="max-h-72 overflow-y-auto rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead className="w-24">Code</TableHead>
                <TableHead className="w-20">Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={3} className="text-sm text-muted-foreground">
                    No fee types yet.
                  </TableCell>
                </TableRow>
              ) : (
                rows.map((feeType) => (
                  <TableRow key={feeType.id}>
                    <TableCell className="font-medium">{feeType.name}</TableCell>
                    <TableCell className="tabular-figures">
                      {feeType.code || "—"}
                    </TableCell>
                    <TableCell className="text-sm text-muted-foreground">
                      {feeType.is_active ? "Active" : "Inactive"}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
      </DialogContent>
    </Dialog>
  );
}
