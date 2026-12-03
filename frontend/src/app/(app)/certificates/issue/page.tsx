"use client";

/**
 * Issuing a certificate or an ID card.
 *
 * ★ In MKS this was a `GET` — `generate($student, $class, $certificate)` — that
 * rendered a view from ids on the URL with **no permission check**, and recorded
 * nothing. `Generatecertificate` had one check across six methods.
 *
 * Here issuing is a POST behind `certificates.issue`, and it writes a record.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Eye, FileCheck, Printer } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { cn } from "@/lib/utils";
import { certificatesService } from "@/services/certificates";
import { PrintIssuedDocument } from "@/features/certificates/print-issued-document";
import { printWhenImagesReady, SvgImage } from "@/features/certificates/svg-image";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { staffService } from "@/services/staff";
import { DOCUMENT_KINDS, type DocumentArtwork, type DocumentKind, type IssuedDocument } from "@/types/certificates";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function IssueDocumentsPage() {
  const queryClient = useQueryClient();

  const [kind, setKind] = useState<DocumentKind>("certificate");
  const [templateId, setTemplateId] = useState("");
  const [recipientId, setRecipientId] = useState("");
  const [issuedOn, setIssuedOn] = useState("");
  const [preview, setPreview] = useState("");
  const [previewSvg, setPreviewSvg] = useState("");
  /** ID cards: the back, and whether the card stands upright. */
  const [previewBack, setPreviewBack] = useState("");
  const [previewPortrait, setPreviewPortrait] = useState(false);
  /** What the issuer should know before issuing, such as a missing photo. */
  const [previewNotes, setPreviewNotes] = useState<string[]>([]);

  function clearPreview() {
    setPreview("");
    setPreviewSvg("");
    setPreviewBack("");
    setPreviewNotes([]);
  }
  const [printDocument, setPrintDocument] = useState<IssuedDocument | null>(null);
  const [printArtwork, setPrintArtwork] = useState<DocumentArtwork | null>(null);
  /** One key per issue attempt: a retried request cannot issue twice. */
  const requestKey = useRef<string | null>(null);
  useEffect(() => {
    requestKey.current = null;
  }, [kind, templateId, recipientId, issuedOn]);
  useEffect(() => {
    const clear = () => setPrintDocument(null);
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, []);

  async function printIssuedDocument(document: IssuedDocument) {
    let artwork: DocumentArtwork | null = null;
    if (document.has_artwork) {
      try {
        artwork = await certificatesService.artwork(document.id);
      } catch (error) {
        toast.error(message(error, "Could not load the print artwork."));
        return;
      }
    }
    flushSync(() => {
      setPrintArtwork(artwork);
      setPrintDocument(document);
    });
    await printWhenImagesReady();
  }

  const designs = useQuery({
    queryKey: ["certificates", "designs"],
    queryFn: () =>
      certificatesService.listDesigns({ is_active: true, status: "approved", page_size: 100 }),
  });

  const cardDesigns = useQuery({
    queryKey: ["certificates", "id-card-designs"],
    queryFn: () =>
      certificatesService.listIdCardDesigns({ is_active: true, status: "approved", page_size: 100 }),
  });

  const learners = useQuery({
    queryKey: ["learners", "for-certificates"],
    queryFn: () => learnersService.list({ page_size: 200 }),
  });
  const staff = useQuery({
    queryKey: ["staff", "for-certificates"],
    queryFn: () => staffService.list({ is_active: true, page_size: 200 }),
  });

  const expiring = useQuery({
    queryKey: ["certificates", "expiring"],
    queryFn: () => certificatesService.expiring(),
  });

  const recent = useQuery({
    queryKey: ["certificates", "recent"],
    queryFn: () =>
      certificatesService.listIssued({ page_size: 10, ordering: "-id" }),
  });

  const templates =
    kind === "certificate" ? designs.data?.results : cardDesigns.data?.results;
  const selectedTemplate = templates?.find((template) => String(template.id) === templateId);
  const isStaff = selectedTemplate?.audience === "staff";

  const issue = useMutation({
    mutationFn: () => {
      requestKey.current ??= crypto.randomUUID();
      const payload = {
        template: Number(templateId),
        ...(isStaff ? { staff: Number(recipientId) } : { learner: Number(recipientId) }),
        issued_on: issuedOn || undefined,
        request_key: requestKey.current,
      };
      return kind === "certificate"
        ? certificatesService.issueCertificate(payload)
        : certificatesService.issueIdCard(payload);
    },
    onSuccess: (document) => {
      requestKey.current = null;
      toast.success(`${document.serial} issued to ${document.recipient_name}.`);
      clearPreview();
      setPreview(document.rendered_body);
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not issue that.")),
  });

  const showPreview = useMutation({
    mutationFn: async () => {
      const payload = {
        template: Number(templateId),
        ...(isStaff ? { staff: Number(recipientId) } : { learner: Number(recipientId) }),
      };
      if (kind === "certificate") {
        const result = await certificatesService.preview(payload);
        return { body: result.body, front: result.svg ?? "", back: "", portrait: false, notes: result.notes ?? [] };
      }
      const result = await certificatesService.previewCard(payload);
      return {
        body: result.body,
        front: result.front ?? "",
        back: result.back ?? "",
        portrait: (result.height_mm ?? 0) > (result.width_mm ?? 0),
        notes: result.notes ?? [],
      };
    },
    onSuccess: (result) => {
      setPreview(result.body);
      setPreviewSvg(result.front);
      setPreviewBack(result.back);
      setPreviewPortrait(result.portrait);
      setPreviewNotes(result.notes);
    },
    onError: (error) => toast.error(message(error, "Could not render that.")),
  });

  const expiringRows = expiring.data?.rows ?? [];
  const recentRows = recent.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Issue Documents"
        description="Every document issued is recorded — with its serial, its recipient and the wording used."
        crumbs={[{ label: "Certificates" }, { label: "Issue" }]}
      />

      {expiringRows.length > 0 ? (
        <Card className="mb-6 border-amber-500/40">
          <CardContent className="flex items-center gap-3 pt-6 text-sm">
            <FileCheck className="size-4 text-amber-500" aria-hidden />
            <span>
              <span className="font-medium">{expiringRows.length}</span> ID card
              {expiringRows.length === 1 ? "" : "s"}{" "}
              {expiringRows.length === 1 ? "expires" : "expire"} within 30 days.
            </span>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <PermissionGate
          module="certificates.issue"
          action="add"
          fallback={
            <Card>
              <CardContent className="pt-6 text-sm text-muted-foreground">
                You can see the register but not issue a document.
              </CardContent>
            </Card>
          }
        >
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Issue a document</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="is-kind">Kind</Label>
                <Select
                  value={kind}
                  onValueChange={(value) => {
                    setKind(value as DocumentKind);
                    setTemplateId("");
                    setRecipientId("");
                    clearPreview();
                  }}
                >
                  <SelectTrigger id="is-kind">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {DOCUMENT_KINDS.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="is-template">Design</Label>
                <Select value={templateId} onValueChange={(value) => { setTemplateId(value); setRecipientId(""); clearPreview(); }}>
                  <SelectTrigger id="is-template">
                    <SelectValue placeholder="Choose a design" />
                  </SelectTrigger>
                  <SelectContent>
                    {templates?.map((template) => (
                      <SelectItem key={template.id} value={String(template.id)}>
                        {template.name} · {template.audience_display}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="is-recipient">{isStaff ? "Staff member" : "Learner"}</Label>
                <Select value={recipientId} onValueChange={(value) => { setRecipientId(value); clearPreview(); }} disabled={!selectedTemplate}>
                  <SelectTrigger id="is-recipient">
                    <SelectValue placeholder={selectedTemplate ? `Choose ${isStaff ? "a staff member" : "a learner"}` : "Choose a design first"} />
                  </SelectTrigger>
                  <SelectContent>
                    {isStaff ? staff.data?.results.map((member) => (
                      <SelectItem key={member.id} value={String(member.id)}>{member.employee_id} — {member.full_name}</SelectItem>
                    )) : learners.data?.results.map((learner) => (
                      <SelectItem key={learner.id} value={String(learner.id)}>
                        {learner.admission_no} — {learner.first_name}{" "}
                        {learner.last_name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="is-date">Issued on</Label>
                <Input
                  id="is-date"
                  type="date"
                  value={issuedOn}
                  onChange={(event) => setIssuedOn(event.target.value)}
                />
              </div>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  className="flex-1"
                  onClick={() => showPreview.mutate()}
                  disabled={
                    templateId === "" || recipientId === "" || showPreview.isPending
                  }
                >
                  <Eye className="size-4" aria-hidden /> Preview
                </Button>
                <Button
                  className="flex-1"
                  onClick={() => issue.mutate()}
                  disabled={
                    templateId === "" || recipientId === "" || issue.isPending
                  }
                >
                  Issue
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">
                A preview shows what will print, and anything to check first, without issuing anything.
              </p>
            </CardContent>
          </Card>
        </PermissionGate>

        <div className="space-y-6">
          {preview || previewSvg ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">{previewSvg ? "Preview" : "Wording"}</CardTitle>
              </CardHeader>
              <CardContent>
                {previewNotes.length ? (
                  <div className="mb-3 space-y-1 rounded-md border border-amber-500/40 bg-amber-50 p-3 text-sm text-amber-900" role="status">
                    {previewNotes.map((note) => (
                      <p key={note} className="flex items-start gap-2">
                        <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
                        {note}
                      </p>
                    ))}
                  </div>
                ) : null}
                {previewSvg && previewBack ? (
                  <div className="space-y-2">
                    <div className={cn("grid gap-3", previewPortrait ? "grid-cols-2 max-w-md" : "sm:grid-cols-2")}>
                      {[
                        ["Front", previewSvg],
                        ["Back", previewBack],
                      ].map(([label, svg]) => (
                        <figure key={label} className="space-y-1">
                          <SvgImage svg={svg} alt={`Preview of the card, ${label.toLowerCase()}`} className="w-full rounded-md border shadow-sm" />
                          <figcaption className="text-xs text-muted-foreground">{label}</figcaption>
                        </figure>
                      ))}
                    </div>
                    <p className="text-xs text-muted-foreground">Preview only, marked SAMPLE. The issued card carries its card number and verification code instead.</p>
                  </div>
                ) : previewSvg ? (
                  <div className="space-y-2">
                    <SvgImage svg={previewSvg} alt="Preview of the printed certificate" className="w-full rounded-md border shadow-sm" />
                    <p className="text-xs text-muted-foreground">Preview only, marked SAMPLE. The issued copy carries its serial and verification code instead.</p>
                  </div>
                ) : (
                  <p className="whitespace-pre-wrap rounded-md border bg-muted/30 p-4 text-sm">
                    {preview}
                  </p>
                )}
              </CardContent>
            </Card>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Recently issued</CardTitle>
            </CardHeader>
            <CardContent>
              {recent.isLoading ? (
                <TableSkeleton rows={5} columns={4} />
              ) : recent.isError ? (
                <ErrorState
                  message="Could not load recent issues."
                  onRetry={() => recent.refetch()}
                />
              ) : recentRows.length === 0 ? (
                <EmptyState
                  title="Nothing issued yet"
                  description="Documents you issue are recorded here."
                />
              ) : (
                <div className="overflow-x-auto rounded-md border">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-32">Serial</TableHead>
                        <TableHead className="w-28">Kind</TableHead>
                        <TableHead>Recipient</TableHead>
                        <TableHead className="w-28">Issued</TableHead>
                        <TableHead className="w-24">Valid</TableHead>
                        <TableHead><span className="sr-only">Print</span></TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {recentRows.map((row) => (
                        <TableRow key={row.id}>
                          <TableCell className="tabular-figures font-medium">
                            {row.serial}
                          </TableCell>
                          <TableCell className="text-muted-foreground">
                            {row.kind_display}
                          </TableCell>
                          <TableCell>
                            {row.recipient_name}
                            {row.admission_no ? (
                              <span className="ms-2 text-xs text-muted-foreground tabular-figures">
                                {row.admission_no}
                              </span>
                            ) : null}
                          </TableCell>
                          <TableCell className="tabular-figures text-muted-foreground">
                            {row.issued_on}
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
                            {row.is_valid && (row.rendered_body || row.has_artwork) ? (
                              <Button variant="outline" size="sm" onClick={() => printIssuedDocument(row)}><Printer className="size-4" aria-hidden /> Print</Button>
                            ) : row.kind === "id_card" && !row.rendered_body ? <span className="text-xs text-muted-foreground">No saved print details</span> : null}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
      {printDocument ? <PrintIssuedDocument document={printDocument} artwork={printArtwork} /> : null}
    </>
  );
}
