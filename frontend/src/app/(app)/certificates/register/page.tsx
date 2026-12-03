"use client";

/**
 * ★ The issue register — the record legacy had no way to produce.
 *
 * `certificates` and `id_card` held templates. Nothing anywhere recorded that a
 * document had been produced for a learner: not when, not by whom, not from
 * which template.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, IdCard, Printer, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { certificatesService } from "@/services/certificates";
import { CardSheet, PrintIssuedDocument } from "@/features/certificates/print-issued-document";
import { printWhenImagesReady } from "@/features/certificates/svg-image";
import { ApiError } from "@/services/client";
import { DOCUMENT_KINDS, type DocumentArtwork, type IssuedDocument } from "@/types/certificates";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function IssueRegisterPage() {
  const queryClient = useQueryClient();

  const [kind, setKind] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [validOnly, setValidOnly] = useState(false);
  const [reason, setReason] = useState("");
  const [printDocument, setPrintDocument] = useState<IssuedDocument | null>(null);
  const [printArtwork, setPrintArtwork] = useState<DocumentArtwork | null>(null);
  const [cardSheet, setCardSheet] = useState<{ serial: string; artwork: DocumentArtwork }[] | null>(null);
  const [sheetLoading, setSheetLoading] = useState(false);
  useEffect(() => {
    const clear = () => {
      setPrintDocument(null);
      setPrintArtwork(null);
      setCardSheet(null);
    };
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, []);

  async function print(id: number) {
    try {
      const document = await certificatesService.getIssued(id);
      if (!document.is_valid) { toast.error("Only current, valid documents can be printed."); return; }
      if (!document.rendered_body && !document.has_artwork) { toast.error("This older document has no saved print details."); return; }
      const artwork = document.has_artwork ? await certificatesService.artwork(document.id) : null;
      flushSync(() => {
        setCardSheet(null);
        setPrintArtwork(artwork);
        setPrintDocument(document);
      });
      await printWhenImagesReady();
    } catch (error) {
      toast.error(message(error, "Could not load that document for printing."));
    }
  }

  /** Every current designed ID card in the list, eight to an A4 sheet. */
  async function printCardSheets() {
    const cards = rows.filter((row) => row.kind === "id_card" && row.is_valid);
    if (cards.length === 0) { toast.error("No current ID cards in this list."); return; }
    setSheetLoading(true);
    try {
      const results = await Promise.all(cards.map((row) =>
        certificatesService.artwork(row.document).then((artwork) => ({ serial: row.serial, artwork })).catch(() => null)));
      const printable = results.filter((item): item is { serial: string; artwork: DocumentArtwork } => item !== null);
      if (printable.length === 0) { toast.error("None of these cards were issued from a print design."); return; }
      if (printable.length < cards.length) toast.info(`${cards.length - printable.length} plain-layout card(s) left out; print those one at a time.`);
      flushSync(() => {
        setPrintDocument(null);
        setCardSheet(printable);
      });
      await printWhenImagesReady();
    } finally {
      setSheetLoading(false);
    }
  }

  const filters = {
    kind: kind === "all" ? undefined : kind,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    valid: validOnly ? "true" : undefined,
  };

  const register = useQuery({
    queryKey: ["certificates", "register", filters],
    queryFn: () => certificatesService.register(filters),
  });

  const expiring = useQuery({
    queryKey: ["certificates", "expiring"],
    queryFn: () => certificatesService.expiring(),
  });

  const revoke = useMutation({
    mutationFn: (id: number) =>
      certificatesService.revoke(id, {
        reason: reason || "Revoked without a stated reason",
      }),
    onSuccess: (document) => {
      toast.success(`${document.serial} revoked.`);
      setReason("");
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not revoke that.")),
  });

  const rows = register.data?.rows ?? [];
  const expiringRows = expiring.data?.rows ?? [];

  return (
    <>
      <PageHeader
        title="Issue Register"
        description="Every certificate and ID card the school has handed over."
        crumbs={[{ label: "Certificates" }, { label: "Register" }]}
      />

      {expiringRows.length > 0 ? (
        <Card className="mb-6">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle className="text-base">
              ID cards expiring ({expiringRows.length})
            </CardTitle>
            <Button variant="outline" size="sm" asChild>
              <a href={certificatesService.expiringCsvUrl()}>
                <Download className="size-4" aria-hidden /> Export
              </a>
            </Button>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Serial</TableHead>
                    <TableHead>Recipient</TableHead>
                    <TableHead className="w-28">Valid until</TableHead>
                    <TableHead className="w-28 text-end">Days left</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {expiringRows.map((row) => (
                    <TableRow key={row.document}>
                      <TableCell className="tabular-figures font-medium">
                        {row.serial}
                      </TableCell>
                      <TableCell>{row.recipient}</TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.valid_until}
                      </TableCell>
                      <TableCell className="text-end">
                        {row.has_lapsed ? (
                          <Badge variant="destructive">lapsed</Badge>
                        ) : (
                          <span className="tabular-figures">{row.days_left}</span>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="rg-kind">Kind</Label>
              <Select value={kind} onValueChange={setKind}>
                <SelectTrigger id="rg-kind" className="w-40">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All kinds</SelectItem>
                  {DOCUMENT_KINDS.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="rg-from">From</Label>
              <Input
                id="rg-from"
                type="date"
                value={dateFrom}
                onChange={(event) => setDateFrom(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="rg-to">To</Label>
              <Input
                id="rg-to"
                type="date"
                value={dateTo}
                onChange={(event) => setDateTo(event.target.value)}
              />
            </div>
            <label className="flex h-9 items-center gap-2 text-sm">
              <Checkbox
                checked={validOnly}
                onCheckedChange={(checked) => setValidOnly(checked === true)}
              />
              Current only
            </label>
            <Button variant="outline" onClick={() => void printCardSheets()} disabled={sheetLoading || !rows.some((row) => row.kind === "id_card" && row.is_valid)}>
              <IdCard className="size-4" aria-hidden /> {sheetLoading ? "Preparing…" : "Print card sheets"}
            </Button>
            <Button variant="outline" asChild>
              <a href={certificatesService.registerCsvUrl(filters)}>
                <Download className="size-4" aria-hidden /> Export CSV
              </a>
            </Button>
          </div>

          {register.isLoading ? (
            <TableSkeleton rows={8} columns={7} />
          ) : register.isError ? (
            <ErrorState
              message="Could not load the register."
              onRetry={() => register.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing issued"
              description="No documents match this filter."
            />
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="w-32">Serial</TableHead>
                    <TableHead className="w-28">Kind</TableHead>
                    <TableHead>Recipient</TableHead>
                    <TableHead className="w-40">Design</TableHead>
                    <TableHead className="w-28">Issued</TableHead>
                    <TableHead className="w-28">Valid until</TableHead>
                    <TableHead className="w-24">Status</TableHead>
                    <TableHead className="w-12" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map((row) => (
                    <TableRow key={row.document}>
                      <TableCell className="tabular-figures font-medium">
                        {row.serial}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.kind_display}
                      </TableCell>
                      <TableCell>
                        {row.recipient}
                        {row.admission_no ? (
                          <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                            {row.admission_no}
                          </span>
                        ) : null}
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {row.template}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.issued_on}
                      </TableCell>
                      <TableCell className="tabular-figures text-muted-foreground">
                        {row.valid_until ?? "—"}
                      </TableCell>
                      <TableCell>
                        {row.is_valid ? (
                          <Badge variant="outline">Valid</Badge>
                        ) : (
                          <Badge variant="destructive">
                            {row.revoked_on ? "Revoked" : "Lapsed"}
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell>
                        {row.is_valid ? (
                          <div className="flex items-center gap-1">
                          <PermissionGate module="certificates.issue" action="view">
                            <Button variant="ghost" size="icon" aria-label={`Print ${row.serial}`} onClick={() => print(row.document)}><Printer className="size-4" aria-hidden /></Button>
                          </PermissionGate>
                          <PermissionGate
                            module="certificates.issue"
                            action="approve"
                          >
                            <Button
                              variant="ghost"
                              size="icon"
                              aria-label={`Revoke ${row.serial}`}
                              onClick={() => revoke.mutate(row.document)}
                              disabled={revoke.isPending}
                            >
                              <Undo2 className="size-4" aria-hidden />
                            </Button>
                          </PermissionGate>
                          </div>
                        ) : null}
                      </TableCell>
                    </TableRow>
                  ))}
                  <TableRow className="border-t-2 font-medium">
                    <TableCell colSpan={8}>
                      {register.data?.total} document
                      {register.data?.total === 1 ? "" : "s"}
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </div>
          )}

          <PermissionGate module="certificates.issue" action="approve">
            <div className="space-y-2">
              <Label htmlFor="rg-reason">Reason, used when revoking</Label>
              <Input
                id="rg-reason"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Why the document is being withdrawn"
              />
            </div>
          </PermissionGate>
        </CardContent>
      </Card>
      {printDocument ? <PrintIssuedDocument document={printDocument} artwork={printArtwork} /> : null}
      {cardSheet ? <CardSheet cards={cardSheet} /> : null}
    </>
  );
}
