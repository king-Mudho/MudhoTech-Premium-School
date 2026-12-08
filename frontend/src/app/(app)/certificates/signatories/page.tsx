"use client";

/**
 * The people who sign certificates, with their signature images.
 *
 * BR-CRT-017  Signatures are checked and re-encoded on upload, white paper is
 *             made transparent, and the image is kept in the database (never
 *             at a public address).
 * BR-CRT-018  Withdrawing a signatory stops new certificates using their
 *             signature; documents already issued keep it.
 * BR-CRT-019  A signatory used by a layout cannot be deleted; withdraw instead.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PenLine, Plus, Trash2, Upload, UserCheck, UserX } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/providers/auth-provider";
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import type { Signatory } from "@/types/certificates";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

type Editing = { mode: "add" } | { mode: "edit"; signatory: Signatory };

function SignatoryDialog({ editing, onClose }: { editing: Editing; onClose: () => void }) {
  const queryClient = useQueryClient();
  const current = editing.mode === "edit" ? editing.signatory : null;
  const [name, setName] = useState(current?.name ?? "");
  const [title, setTitle] = useState(current?.title ?? "");
  const [file, setFile] = useState<File | null>(null);

  const save = useMutation({
    mutationFn: () => {
      const form = new FormData();
      form.append("name", name.trim());
      form.append("title", title.trim());
      if (file) form.append("signature", file);
      return current
        ? certificatesService.updateSignatory(current.id, form)
        : certificatesService.createSignatory(form);
    },
    onSuccess: () => {
      toast.success(current ? "Signatory updated." : "Signatory added.");
      queryClient.invalidateQueries({ queryKey: ["certificates"] });
      onClose();
    },
    onError: (error) => toast.error(message(error, "Could not save the signatory.")),
  });

  const ready = name.trim() && title.trim() && (current || file);

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{current ? `Edit ${current.name}` : "Add a signatory"}</DialogTitle>
          <DialogDescription>
            Sign in dark ink on plain white paper and scan or photograph it straight on. The white
            background is removed so the signature prints cleanly on any design.
          </DialogDescription>
        </DialogHeader>
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (ready) save.mutate();
          }}
        >
          <div className="space-y-2">
            <Label htmlFor="sig-name">Name as printed</Label>
            <Input id="sig-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="sig-title">Title</Label>
            <Input
              id="sig-title"
              value={title}
              maxLength={120}
              placeholder="e.g. Headteacher"
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="sig-file">{current ? "Replace signature (optional)" : "Signature image"}</Label>
            <Input
              id="sig-file"
              type="file"
              accept="image/png,image/jpeg"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <p className="text-xs text-muted-foreground">
              PNG or JPEG, up to 2 MB. At least 600 pixels wide prints sharply; small images are
              flagged in the template editor.
            </p>
            {current && file ? (
              <p className="text-xs text-amber-700">
                Certificates issued from now on use the new signature. Ones already issued keep the old one.
              </p>
            ) : null}
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!ready || save.isPending}>
              {save.isPending ? "Saving…" : current ? "Save" : "Add signatory"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export default function SignatoriesPage() {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canAdd = can("certificates.signatory", "add");
  const canChange = can("certificates.signatory", "change");
  const canDelete = can("certificates.signatory", "delete");
  const [editing, setEditing] = useState<Editing | null>(null);
  const [deleting, setDeleting] = useState<Signatory | null>(null);

  const list = useQuery({
    queryKey: ["certificates", "signatories"],
    queryFn: () => certificatesService.listSignatories(),
  });

  const toggle = useMutation({
    mutationFn: (s: Signatory) => {
      const form = new FormData();
      form.append("is_active", String(!s.is_active));
      return certificatesService.updateSignatory(s.id, form);
    },
    onSuccess: (s) => {
      toast.success(s.is_active ? `${s.name} can sign again.` : `${s.name} withdrawn.`);
      queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not update the signatory.")),
  });

  const remove = useMutation({
    mutationFn: (s: Signatory) => certificatesService.deleteSignatory(s.id),
    onSuccess: () => {
      toast.success("Signatory deleted.");
      setDeleting(null);
      queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => {
      setDeleting(null);
      toast.error(message(error, "Could not delete the signatory."));
    },
  });

  return (
    <>
      <PageHeader
        title="Signatories"
        description="The people whose signatures appear on certificates."
        crumbs={[{ label: "Certificates" }, { label: "Signatories" }]}
        actions={
          canAdd ? (
            <Button onClick={() => setEditing({ mode: "add" })}>
              <Plus className="size-4" aria-hidden />
              Add signatory
            </Button>
          ) : undefined
        }
      />

      {list.isLoading ? (
        <LoadingState label="Loading signatories…" />
      ) : list.isError ? (
        <ErrorState message="Could not load signatories." onRetry={() => list.refetch()} />
      ) : !list.data?.length ? (
        <EmptyState
          icon={PenLine}
          title="No signatories yet"
          description="Add the headteacher and anyone else who signs certificates, then place their signature in the template editor."
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {list.data.map((s) => (
            <Card key={s.id} className={s.is_active ? undefined : "opacity-70"}>
              <CardContent className="space-y-3 pt-6">
                <div className="flex h-24 items-center justify-center rounded-md border bg-white p-2">
                  {/* eslint-disable-next-line @next/next/no-img-element -- a data URI, not a remote image */}
                  <img src={s.signature} alt={`Signature of ${s.name}`} className="max-h-full max-w-full object-contain" />
                </div>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate font-medium">{s.name}</p>
                    <p className="truncate text-sm text-muted-foreground">{s.title}</p>
                  </div>
                  <Badge variant={s.is_active ? "secondary" : "outline"}>{s.is_active ? "Active" : "Withdrawn"}</Badge>
                </div>
                <p className="text-xs text-muted-foreground">
                  {s.width_px}×{s.height_px} px · used by {s.layout_count} layout{s.layout_count === 1 ? "" : "s"}
                </p>
                {canChange || canDelete ? (
                  <div className="flex flex-wrap gap-2">
                    {canChange ? (
                      <>
                        <Button size="sm" variant="outline" onClick={() => setEditing({ mode: "edit", signatory: s })}>
                          <Upload className="size-4" aria-hidden />
                          Edit
                        </Button>
                        <Button size="sm" variant="outline" disabled={toggle.isPending} onClick={() => toggle.mutate(s)}>
                          {s.is_active ? <UserX className="size-4" aria-hidden /> : <UserCheck className="size-4" aria-hidden />}
                          {s.is_active ? "Withdraw" : "Reinstate"}
                        </Button>
                      </>
                    ) : null}
                    {canDelete && s.layout_count === 0 ? (
                      <Button size="sm" variant="outline" onClick={() => setDeleting(s)}>
                        <Trash2 className="size-4" aria-hidden />
                        Delete
                      </Button>
                    ) : null}
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {editing ? <SignatoryDialog editing={editing} onClose={() => setEditing(null)} /> : null}

      {deleting ? (
        <Dialog open onOpenChange={(open) => !open && setDeleting(null)}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Delete {deleting.name}?</DialogTitle>
              <DialogDescription>
                Their signature image is removed permanently. Certificates already issued keep the signature
                printed on them.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button variant="outline" onClick={() => setDeleting(null)}>
                Cancel
              </Button>
              <Button variant="destructive" disabled={remove.isPending} onClick={() => remove.mutate(deleting)}>
                Delete
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      ) : null}
    </>
  );
}
