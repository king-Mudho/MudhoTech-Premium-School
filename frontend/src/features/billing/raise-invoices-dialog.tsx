"use client";

/**
 * Raise invoices for a whole class from a fee structure.
 *
 * One invoice per enrolled learner, each a copy of the structure's lines at
 * this moment. Learners who already have an invoice for the structure's term
 * are skipped, not double-charged — the server reports how many of each.
 */

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileStack } from "lucide-react";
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
import { academicsService } from "@/services/academics";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";

export function RaiseInvoicesDialog() {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [structure, setStructure] = useState("");
  const [classSection, setClassSection] = useState("");
  const [issuedOn, setIssuedOn] = useState("");
  const [dueOn, setDueOn] = useState("");

  const structures = useQuery({
    queryKey: ["billing", "fee-structures"],
    queryFn: () => billingService.listStructures({ page_size: 200, is_active: true }),
    enabled: open,
  });
  const sections = useQuery({
    queryKey: ["academics", "class-sections"],
    queryFn: () => academicsService.listClassSections({ page_size: 200 }),
    enabled: open,
  });

  const chosen = useMemo(
    () => structures.data?.results.find((s) => String(s.id) === structure),
    [structures.data, structure]
  );

  // When the structure is scoped to a class level, only offer its sections.
  const sectionRows = (sections.data?.results ?? []).filter(
    (cs) =>
      cs.is_active &&
      (!chosen?.class_level || cs.class_level === chosen.class_level)
  );

  const raise = useMutation({
    mutationFn: () =>
      billingService.raiseForClass({
        structure: Number(structure),
        class_section: Number(classSection),
        issued_on: issuedOn || undefined,
        due_on: dueOn || null,
      }),
    onSuccess: (result) => {
      toast.success(
        `${result.raised} raised, ${result.skipped} already had one for this term.`
      );
      void queryClient.invalidateQueries({ queryKey: ["billing"] });
      setOpen(false);
      setClassSection("");
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not raise the invoices."
      );
    },
  });

  const canSubmit = Boolean(structure) && Boolean(classSection);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm">
          <FileStack className="size-4" aria-hidden /> Raise invoices
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Raise invoices for a class</DialogTitle>
          <DialogDescription>
            One invoice per enrolled learner. Anyone already invoiced for this
            term is skipped.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="ri-structure">Fee structure</Label>
            <Select
              value={structure}
              onValueChange={(value) => {
                setStructure(value);
                setClassSection("");
              }}
            >
              <SelectTrigger id="ri-structure">
                <SelectValue placeholder="Select a structure" />
              </SelectTrigger>
              <SelectContent>
                {structures.data?.results.map((s) => (
                  <SelectItem key={s.id} value={String(s.id)}>
                    {s.name} — {s.term_name}
                    {s.class_level_name ? ` · ${s.class_level_name}` : ""}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            {chosen && chosen.lines.length === 0 ? (
              <p className="text-xs text-destructive">
                This structure has no charges, so every invoice would come to
                zero.
              </p>
            ) : null}
          </div>

          <div className="space-y-2">
            <Label htmlFor="ri-class">Class</Label>
            <Select value={classSection} onValueChange={setClassSection}>
              <SelectTrigger id="ri-class">
                <SelectValue placeholder="Select a class" />
              </SelectTrigger>
              <SelectContent>
                {sectionRows.map((cs) => (
                  <SelectItem key={cs.id} value={String(cs.id)}>
                    {cs.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <Label htmlFor="ri-issued">Issued on (optional)</Label>
              <Input
                id="ri-issued"
                type="date"
                value={issuedOn}
                onChange={(event) => setIssuedOn(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="ri-due">Due on (optional)</Label>
              <Input
                id="ri-due"
                type="date"
                value={dueOn}
                onChange={(event) => setDueOn(event.target.value)}
              />
            </div>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || raise.isPending} onClick={() => raise.mutate()}>
            {raise.isPending ? "Raising…" : "Raise invoices"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
