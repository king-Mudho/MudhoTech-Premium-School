"use client";

/**
 * Document numbering — receipt, invoice, payslip and certificate numbers.
 *
 * ★ BR-BIL-002: MKS derived a receipt number from `COUNT(*) + 1`, so deleting
 * any deposit row made the next receipt collide with a live one, and two
 * concurrent payments could take the same number. Here each sequence has a
 * monotonic counter allocated under a row lock — it is never rewound.
 *
 * What is editable is only the *presentation*: the prefix and the zero-padding
 * width. The counter is not settable from this screen.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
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
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { settingsService } from "@/services/settings";
import type { NumberSequence } from "@/types/api";

function EditDialog({
  sequence,
  onClose,
}: {
  sequence: NumberSequence;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [prefix, setPrefix] = useState(sequence.prefix);
  const [padding, setPadding] = useState(String(sequence.padding));

  const save = useMutation({
    mutationFn: () =>
      settingsService.updateNumberSequence(sequence.id, {
        prefix,
        padding: Number(padding),
      }),
    onSuccess: (updated) => {
      toast.success(`${updated.name} updated. Next: ${updated.next_number_preview}`);
      void queryClient.invalidateQueries({ queryKey: ["settings", "number-sequences"] });
      onClose();
    },
    onError: (error) => {
      toast.error(
        error instanceof ApiError ? error.message : "Could not update the sequence."
      );
    },
  });

  const paddingValid = /^\d+$/.test(padding) && Number(padding) >= 1 && Number(padding) <= 12;

  return (
    <Dialog open onOpenChange={(next) => (next ? null : onClose())}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{sequence.name}</DialogTitle>
          <DialogDescription>
            Presentation only. The counter is monotonic and cannot be set here.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="seq-prefix">Prefix</Label>
            <Input
              id="seq-prefix"
              value={prefix}
              maxLength={16}
              placeholder="e.g. RCT-"
              onChange={(event) => setPrefix(event.target.value)}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="seq-padding">Zero-padding width</Label>
            <Input
              id="seq-padding"
              className="w-28"
              inputMode="numeric"
              value={padding}
              onChange={(event) => setPadding(event.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              Preview:{" "}
              <code>
                {prefix}
                {String(sequence.next_value).padStart(
                  paddingValid ? Number(padding) : sequence.padding,
                  "0"
                )}
              </code>
            </p>
          </div>
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!paddingValid || save.isPending}
            onClick={() => save.mutate()}
          >
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function NumberingPage() {
  const { can } = useAuth();
  const canEdit = can("administration.numbering", "change");
  const [editing, setEditing] = useState<NumberSequence | null>(null);

  const sequences = useQuery({
    queryKey: ["settings", "number-sequences"],
    queryFn: () => settingsService.listNumberSequences({ page_size: 100 }),
  });

  const rows = sequences.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Document Numbering"
        description="Receipts, invoices, payslips and certificates. Counters are monotonic; only the prefix and padding are configurable."
        crumbs={[{ label: "Settings" }, { label: "Document Numbering" }]}
      />

      <Card>
        <CardContent className="pt-6">
          {sequences.isLoading ? (
            <TableSkeleton rows={6} columns={5} />
          ) : sequences.isError ? (
            <ErrorState
              message="Could not load number sequences."
              onRetry={() => sequences.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="No sequences"
              description="Modules declare the sequences they need. Run seed_foundation to install them."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Sequence</TableHead>
                    <TableHead className="w-28">Prefix</TableHead>
                    <TableHead className="w-24 text-end">Padding</TableHead>
                    <TableHead className="w-40 text-end">Next number</TableHead>
                    {canEdit ? <TableHead className="w-20" /> : null}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((seq) => (
                    <TableRow key={seq.id}>
                      <TableCell>
                        <div className="font-medium">{seq.name}</div>
                        <code className="text-xs text-muted-foreground">
                          {seq.key}
                        </code>
                      </TableCell>
                      <TableCell className="tabular-figures">
                        {seq.prefix || "—"}
                      </TableCell>
                      <TableCell className="text-end tabular-figures">
                        {seq.padding}
                      </TableCell>
                      <TableCell className="text-end">
                        <code className="tabular-figures">
                          {seq.next_number_preview}
                        </code>
                      </TableCell>
                      {canEdit ? (
                        <TableCell className="text-end">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setEditing(seq)}
                          >
                            <Pencil className="size-4" aria-hidden />
                            <span className="sr-only">Edit {seq.name}</span>
                          </Button>
                        </TableCell>
                      ) : null}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          <p className="mt-4 text-sm text-muted-foreground">
            The counter cannot be edited. In the legacy system a receipt number
            was <code>COUNT(*) + 1</code>, so deleting one deposit made the next
            receipt collide with a live one.
          </p>
        </CardContent>
      </Card>

      {editing ? (
        <EditDialog sequence={editing} onClose={() => setEditing(null)} />
      ) : null}
    </>
  );
}
