"use client";

/**
 * Link a guardian to a learner — an existing one, or a new record.
 *
 * ★ A guardian is a person, not columns on a learner row. Legacy kept
 * `father_name`, `mother_name`, `guardian_name` and their phones on `students`,
 * so a family of three children held the same parent three times. Here the
 * guardian is one record linked many-to-many, and the first one linked becomes
 * the contact of record.
 */

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UserPlus } from "lucide-react";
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import type { GuardianRelationship } from "@/types/learners";

const RELATIONSHIPS: GuardianRelationship[] = [
  "mother",
  "father",
  "guardian",
  "other",
];

export function LinkGuardianDialog({ learnerId }: { learnerId: number }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"existing" | "new">("existing");
  const [existingId, setExistingId] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const [email, setEmail] = useState("");
  const [search, setSearch] = useState("");
  const [relationship, setRelationship] = useState<GuardianRelationship>("guardian");
  const [isPrimary, setIsPrimary] = useState(false);

  const guardians = useQuery({
    queryKey: ["learners", "guardians", "search", search],
    queryFn: () => learnersService.listGuardians({ search: search || undefined, page_size: 50 }),
    enabled: open,
  });

  const reset = () => {
    setExistingId("");
    setFirstName("");
    setLastName("");
    setPhone("");
    setAddress("");
    setEmail("");
    setSearch("");
    setRelationship("guardian");
    setIsPrimary(false);
    setMode("existing");
  };

  const link = useMutation({
    mutationFn: async () => {
      let guardianId = Number(existingId);
      if (mode === "new") {
        const created = await learnersService.createGuardian({
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          phone: phone.trim(),
          address: address.trim(),
          email: email.trim(),
        });
        guardianId = created.id;
        // If linking fails, retry with the already-created record rather than
        // silently creating a duplicate guardian on the next attempt.
        setExistingId(String(created.id));
        setMode("existing");
      }
      return learnersService.addGuardian(learnerId, {
        guardian: guardianId,
        relationship,
        is_primary: isPrimary,
      });
    },
    onSuccess: (linkRow) => {
      toast.success(`${linkRow.guardian_name} linked as ${linkRow.relationship}.`);
      void queryClient.invalidateQueries({ queryKey: ["learners"] });
      setOpen(false);
      reset();
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not link the guardian."
      );
    },
  });

  const canSubmit =
    mode === "existing"
      ? Boolean(existingId)
      : firstName.trim().length > 0 && lastName.trim().length > 0 && phone.trim().length > 0 && address.trim().length > 0;

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) reset();
      }}
    >
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          <UserPlus className="size-4" aria-hidden /> Link guardian
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Link a guardian</DialogTitle>
          <DialogDescription>
            Reuse an existing guardian across siblings, or add a new person.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="flex gap-2">
            <Button
              type="button"
              size="sm"
              variant={mode === "existing" ? "default" : "outline"}
              onClick={() => setMode("existing")}
            >
              Existing guardian
            </Button>
            <Button
              type="button"
              size="sm"
              variant={mode === "new" ? "default" : "outline"}
              onClick={() => setMode("new")}
            >
              New guardian
            </Button>
          </div>

          {mode === "existing" ? (
            <div className="space-y-2">
              <Label htmlFor="lg-existing">Guardian</Label>
              <Input aria-label="Search guardians by name, phone or email" placeholder="Search by name, phone or email" value={search} onChange={(event) => { setSearch(event.target.value); setExistingId(""); }} />
              <Select value={existingId} onValueChange={setExistingId}>
                <SelectTrigger id="lg-existing">
                  <SelectValue placeholder="Select a guardian" />
                </SelectTrigger>
                <SelectContent>
                  {guardians.data?.results.map((g) => (
                    <SelectItem key={g.id} value={String(g.id)}>
                      {g.full_name}
                      {g.phone ? ` · ${g.phone}` : ""}
                      {g.learner_count > 0 ? ` · ${g.learner_count} on roll` : ""}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {(guardians.data?.results.length ?? 0) === 0 && !guardians.isLoading ? (
                <p className="text-xs text-muted-foreground">
                  {search ? "No guardians match this search." : "No guardians on file yet. Switch to “New guardian”."}
                </p>
              ) : null}
            </div>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-2">
                <Label htmlFor="lg-first">First name</Label>
                <Input
                  id="lg-first"
                  value={firstName}
                  onChange={(event) => setFirstName(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="lg-last">Last name</Label>
                <Input
                  id="lg-last"
                  value={lastName}
                  onChange={(event) => setLastName(event.target.value)}
                />
              </div>
              <div className="col-span-2 space-y-2">
                <Label htmlFor="lg-phone">Phone *</Label>
                <Input
                  id="lg-phone"
                  value={phone}
                  onChange={(event) => setPhone(event.target.value)}
                />
              </div>
              <div className="col-span-2 space-y-2">
                <Label htmlFor="lg-address">Residential address *</Label>
                <Input id="lg-address" value={address} onChange={(event) => setAddress(event.target.value)} />
              </div>
              <div className="col-span-2 space-y-2">
                <Label htmlFor="lg-email">Email (optional)</Label>
                <Input id="lg-email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} />
              </div>
            </div>
          )}

          <div className="space-y-2">
            <Label htmlFor="lg-rel">Relationship</Label>
            <Select
              value={relationship}
              onValueChange={(value) =>
                setRelationship(value as GuardianRelationship)
              }
            >
              <SelectTrigger id="lg-rel">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {RELATIONSHIPS.map((r) => (
                  <SelectItem key={r} value={r} className="capitalize">
                    {r}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <label className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={isPrimary}
              onCheckedChange={(checked) => setIsPrimary(checked === true)}
            />
            Contact of record (primary). The first guardian linked becomes this
            automatically.
          </label>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button disabled={!canSubmit || link.isPending} onClick={() => link.mutate()}>
            {link.isPending ? "Linking…" : "Link guardian"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
