"use client";

/**
 * One layout in the template editor.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Pencil } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { LayoutEditor } from "@/features/certificates/layout-editor/layout-editor";
import { useAuth } from "@/providers/auth-provider";
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";

export default function LayoutEditorPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const canEdit = can("certificates.template", "change");
  const [renaming, setRenaming] = useState<string | null>(null);

  const layout = useQuery({
    queryKey: ["certificates", "layouts", "one", id],
    queryFn: () => certificatesService.getLayout(id),
    enabled: Number.isFinite(id),
    // The editor keeps its own working copy; refetching would not change it.
    refetchOnWindowFocus: false,
  });
  const options = useQuery({ queryKey: ["certificates", "layout-options"], queryFn: certificatesService.layoutOptions });

  const rename = useMutation({
    mutationFn: (name: string) => certificatesService.renameLayout(id, { name }),
    onSuccess: () => {
      setRenaming(null);
      void queryClient.invalidateQueries({ queryKey: ["certificates", "layouts"] });
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not rename the layout."),
  });

  if (layout.isLoading || options.isLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-[60vh]" />
      </div>
    );
  }
  if (layout.isError || options.isError || !layout.data || !options.data) {
    return <ErrorState message="Could not open this layout." onRetry={() => void layout.refetch()} />;
  }
  const l = layout.data;

  return (
    <>
      <PageHeader
        title={l.name}
        description={`${l.kind === "id_card" ? "ID card, front and back · " : ""}Version ${l.latest?.number} · used by ${l.template_count} template${l.template_count === 1 ? "" : "s"}. Templates keep the version they were set to until you move them on the Designs page.`}
        crumbs={[{ label: "Certificates" }, { label: "Template editor", href: "/certificates/layouts" }, { label: l.name }]}
        actions={
          <div className="flex items-center gap-2">
            {l.is_archived ? <Badge variant="secondary">Archived</Badge> : null}
            {canEdit && !l.is_archived ? (
              renaming === null ? (
                <Button size="sm" variant="outline" onClick={() => setRenaming(l.name)}>
                  <Pencil className="size-3.5" aria-hidden /> Rename
                </Button>
              ) : (
                <form
                  className="flex items-center gap-1"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (renaming.trim()) rename.mutate(renaming.trim());
                  }}
                >
                  <Input aria-label="Layout name" className="h-8 w-56" maxLength={150} value={renaming} onChange={(e) => setRenaming(e.target.value)} autoFocus />
                  <Button size="sm" type="submit" disabled={rename.isPending}>
                    <Check className="size-3.5" aria-hidden /> Save
                  </Button>
                  <Button size="sm" variant="ghost" type="button" onClick={() => setRenaming(null)}>
                    Cancel
                  </Button>
                </form>
              )
            ) : null}
          </div>
        }
      />
      <LayoutEditor key={l.id} layout={l} options={options.data} canEdit={canEdit} />
    </>
  );
}
