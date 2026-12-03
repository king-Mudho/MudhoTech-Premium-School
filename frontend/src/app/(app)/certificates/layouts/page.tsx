"use client";

/**
 * Template editor gallery: the school's certificate layouts.
 *
 * A new layout starts from one of the design pack's certificates (its text
 * becomes editable, placed where the artwork expects it), from a frame, or
 * from a plain page.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArchiveRestore, Copy, PencilRuler, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { SvgImage } from "@/features/certificates/svg-image";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import type { CertificateLayout } from "@/types/certificates";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

function LayoutThumb({ layout }: { layout: CertificateLayout }) {
  const v = layout.latest;
  const preview = useQuery({
    queryKey: ["certificates", "layout-thumb", v?.id],
    queryFn: () => certificatesService.previewLayout({ page: v!.page, background: v!.background, primary: v!.primary, accent: v!.accent, elements: v!.elements }),
    enabled: !!v,
    staleTime: Infinity,
  });
  const portrait = v?.page === "a4-portrait";
  return (
    <div className={cn("mx-auto flex items-center justify-center bg-muted/50", portrait ? "aspect-[210/297] h-56" : "aspect-[297/210] w-full")}>
      {preview.data ? <SvgImage svg={preview.data.svg} alt={`${layout.name} preview`} className="size-full" /> : <Skeleton className="size-full" />}
    </div>
  );
}

const STARTS = [
  { value: "frame-landscape", label: "Frame, landscape" },
  { value: "frame-portrait", label: "Frame, portrait" },
  { value: "blank-landscape", label: "Plain, landscape" },
  { value: "blank-portrait", label: "Plain, portrait" },
];

export default function LayoutsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const canAdd = can("certificates.template", "add");
  const canChange = can("certificates.template", "change");
  const canDelete = can("certificates.template", "delete");
  const [showArchived, setShowArchived] = useState(false);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [start, setStart] = useState("design:academic-excellence");
  const [copying, setCopying] = useState<CertificateLayout | null>(null);
  const [copyName, setCopyName] = useState("");

  const layouts = useQuery({
    queryKey: ["certificates", "layouts", showArchived],
    queryFn: () => certificatesService.listLayouts({ page_size: 100, is_archived: showArchived }),
    placeholderData: keepPreviousData,
  });
  const options = useQuery({ queryKey: ["certificates", "layout-options"], queryFn: certificatesService.layoutOptions });

  const invalidate = () => void queryClient.invalidateQueries({ queryKey: ["certificates", "layouts"] });

  const create = useMutation({
    mutationFn: () => certificatesService.createLayout({ name, start }),
    onSuccess: (layout) => {
      toast.success(`${layout.name} created.`);
      invalidate();
      router.push(`/certificates/layouts/${layout.id}`);
    },
    onError: (error) => toast.error(message(error, "Could not create the layout.")),
  });
  const duplicate = useMutation({
    mutationFn: () => certificatesService.duplicateLayout(copying!.id, copyName),
    onSuccess: (layout) => {
      toast.success(`${layout.name} created.`);
      setCopying(null);
      invalidate();
    },
    onError: (error) => toast.error(message(error, "Could not copy the layout.")),
  });
  const archive = useMutation({
    mutationFn: (l: CertificateLayout) => certificatesService.archiveLayout(l.id, !l.is_archived),
    onSuccess: (l) => {
      toast.success(l.is_archived ? `${l.name} archived.` : `${l.name} restored.`);
      invalidate();
    },
    onError: (error) => toast.error(message(error, "Could not change that layout.")),
  });
  const remove = useMutation({
    mutationFn: (l: CertificateLayout) => certificatesService.deleteLayout(l.id),
    onSuccess: () => {
      toast.success("Layout deleted.");
      invalidate();
    },
    onError: (error) => toast.error(message(error, "Could not delete that layout.")),
  });

  const rows = layouts.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Template editor"
        description="Lay out certificates in millimetres. The preview is drawn by the same code that draws issued certificates."
        crumbs={[{ label: "Certificates" }, { label: "Designs", href: "/certificates/designs" }, { label: "Template editor" }]}
        actions={
          canAdd ? (
            <Button onClick={() => setCreating(true)}>
              <Plus className="size-4" aria-hidden /> New layout
            </Button>
          ) : null
        }
      />

      <div className="mb-4 flex items-center gap-2 text-sm">
        <label className="flex items-center gap-1.5">
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
          Show archived layouts
        </label>
      </div>

      {layouts.isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-72" />
          ))}
        </div>
      ) : layouts.isError ? (
        <ErrorState message="Could not load layouts." onRetry={() => layouts.refetch()} />
      ) : rows.length === 0 ? (
        <EmptyState
          title={showArchived ? "No archived layouts" : "No layouts yet"}
          description={canAdd && !showArchived ? "Start one from a design-pack certificate, a frame or a plain page." : "Layouts made in the template editor appear here."}
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((layout) => (
            <Card key={layout.id} className="overflow-hidden">
              <Link href={`/certificates/layouts/${layout.id}`} className="block border-b bg-muted/30 p-3" aria-label={`Open ${layout.name}`}>
                <LayoutThumb layout={layout} />
              </Link>
              <CardContent className="space-y-2 p-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <Link href={`/certificates/layouts/${layout.id}`} className="font-medium hover:underline">
                      {layout.name}
                    </Link>
                    <p className="text-xs text-muted-foreground">
                      Version {layout.latest?.number} · {layout.latest?.page === "a4-portrait" ? "A4 portrait" : "A4 landscape"} · used by {layout.template_count} template{layout.template_count === 1 ? "" : "s"}
                    </p>
                  </div>
                  {layout.is_archived ? <Badge variant="secondary">Archived</Badge> : null}
                </div>
                <div className="flex flex-wrap gap-1">
                  <Button asChild size="sm" variant="outline">
                    <Link href={`/certificates/layouts/${layout.id}`}>
                      <PencilRuler className="size-3.5" aria-hidden /> {canChange && !layout.is_archived ? "Edit" : "View"}
                    </Link>
                  </Button>
                  {canAdd ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setCopying(layout);
                        setCopyName(`${layout.name} (copy)`);
                      }}
                    >
                      <Copy className="size-3.5" aria-hidden /> Copy
                    </Button>
                  ) : null}
                  {canChange ? (
                    <Button size="sm" variant="ghost" disabled={archive.isPending} onClick={() => archive.mutate(layout)}>
                      {layout.is_archived ? <ArchiveRestore className="size-3.5" aria-hidden /> : <Archive className="size-3.5" aria-hidden />}
                      {layout.is_archived ? "Restore" : "Archive"}
                    </Button>
                  ) : null}
                  {canDelete && layout.template_count === 0 ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-destructive"
                      disabled={remove.isPending}
                      onClick={() => {
                        if (window.confirm(`Delete ${layout.name} and all ${layout.version_count} of its versions? This cannot be undone.`)) remove.mutate(layout);
                      }}
                    >
                      <Trash2 className="size-3.5" aria-hidden /> Delete
                    </Button>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>New layout</DialogTitle>
            <DialogDescription>Pick a starting point. Everything on it can be moved, resized, restyled or removed.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <Label htmlFor="new-layout-name">Name</Label>
              <Input id="new-layout-name" maxLength={150} value={name} onChange={(e) => setName(e.target.value)} placeholder="Prize-giving 2026" />
            </div>
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium">Start from</legend>
              <div className="grid max-h-72 grid-cols-2 gap-1.5 overflow-auto sm:grid-cols-3">
                {(options.data?.designs ?? []).map((d) => (
                  <label key={d.key} className={cn("flex cursor-pointer items-center gap-2 rounded border p-2 text-xs", start === `design:${d.key}` && "border-primary bg-primary/5")}>
                    <input type="radio" name="layout-start" className="sr-only" checked={start === `design:${d.key}`} onChange={() => setStart(`design:${d.key}`)} />
                    <span className="size-4 shrink-0 rounded-full border" style={{ background: `linear-gradient(135deg, ${d.primary} 50%, ${d.accent} 50%)` }} aria-hidden />
                    {d.title}
                  </label>
                ))}
                {STARTS.map((s) => (
                  <label key={s.value} className={cn("flex cursor-pointer items-center gap-2 rounded border p-2 text-xs", start === s.value && "border-primary bg-primary/5")}>
                    <input type="radio" name="layout-start" className="sr-only" checked={start === s.value} onChange={() => setStart(s.value)} />
                    <span className={cn("shrink-0 border border-foreground/40", s.value.endsWith("portrait") ? "h-4 w-3" : "h-3 w-4")} aria-hidden />
                    {s.label}
                  </label>
                ))}
              </div>
            </fieldset>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setCreating(false)}>
              Cancel
            </Button>
            <Button onClick={() => create.mutate()} disabled={!name.trim() || create.isPending}>
              Create and open
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={copying !== null} onOpenChange={(open) => !open && setCopying(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Copy layout</DialogTitle>
            <DialogDescription>The copy starts from the latest version of {copying?.name}.</DialogDescription>
          </DialogHeader>
          <div className="space-y-1">
            <Label htmlFor="copy-layout-name">Name</Label>
            <Input id="copy-layout-name" maxLength={150} value={copyName} onChange={(e) => setCopyName(e.target.value)} />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setCopying(null)}>
              Cancel
            </Button>
            <Button onClick={() => duplicate.mutate()} disabled={!copyName.trim() || duplicate.isPending}>
              Copy
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
