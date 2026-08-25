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
import { Eye, FileCheck } from "lucide-react";
import { useState } from "react";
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
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { DOCUMENT_KINDS, type DocumentKind } from "@/types/certificates";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function IssueDocumentsPage() {
  const queryClient = useQueryClient();

  const [kind, setKind] = useState<DocumentKind>("certificate");
  const [templateId, setTemplateId] = useState("");
  const [learnerId, setLearnerId] = useState("");
  const [issuedOn, setIssuedOn] = useState("");
  const [preview, setPreview] = useState("");

  const designs = useQuery({
    queryKey: ["certificates", "designs"],
    queryFn: () =>
      certificatesService.listDesigns({ is_active: true, page_size: 100 }),
  });

  const cardDesigns = useQuery({
    queryKey: ["certificates", "id-card-designs"],
    queryFn: () =>
      certificatesService.listIdCardDesigns({ is_active: true, page_size: 100 }),
  });

  const learners = useQuery({
    queryKey: ["learners", "for-certificates"],
    queryFn: () => learnersService.list({ page_size: 200 }),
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

  const issue = useMutation({
    mutationFn: () => {
      const payload = {
        template: Number(templateId),
        learner: Number(learnerId),
        issued_on: issuedOn || undefined,
      };
      return kind === "certificate"
        ? certificatesService.issueCertificate(payload)
        : certificatesService.issueIdCard(payload);
    },
    onSuccess: (document) => {
      toast.success(`${document.serial} issued to ${document.recipient_name}.`);
      setPreview(document.rendered_body);
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(message(error, "Could not issue that.")),
  });

  const showPreview = useMutation({
    mutationFn: () =>
      certificatesService.preview({
        template: Number(templateId),
        learner: Number(learnerId),
      }),
    onSuccess: (result) => setPreview(result.body),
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
                    setPreview("");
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
                <Select value={templateId} onValueChange={setTemplateId}>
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
                <Label htmlFor="is-learner">Learner</Label>
                <Select value={learnerId} onValueChange={setLearnerId}>
                  <SelectTrigger id="is-learner">
                    <SelectValue placeholder="Choose a learner" />
                  </SelectTrigger>
                  <SelectContent>
                    {learners.data?.results.map((learner) => (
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
                {kind === "certificate" ? (
                  <Button
                    variant="outline"
                    className="flex-1"
                    onClick={() => showPreview.mutate()}
                    disabled={
                      templateId === "" || learnerId === "" || showPreview.isPending
                    }
                  >
                    <Eye className="size-4" aria-hidden /> Preview
                  </Button>
                ) : null}
                <Button
                  className="flex-1"
                  onClick={() => issue.mutate()}
                  disabled={
                    templateId === "" || learnerId === "" || issue.isPending
                  }
                >
                  Issue
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">
                A preview renders the wording without issuing anything.
              </p>
            </CardContent>
          </Card>
        </PermissionGate>

        <div className="space-y-6">
          {preview ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Wording</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="whitespace-pre-wrap rounded-md border bg-muted/30 p-4 text-sm">
                  {preview}
                </p>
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
    </>
  );
}
