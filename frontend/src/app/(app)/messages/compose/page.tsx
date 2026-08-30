"use client";

/**
 * Sending email and SMS to the school.
 *
 * ★ Two things legacy did not have: a **preview** that says how many messages a
 * send will cost before it is paid for, and a **permission check on sending**.
 * `admin/Mailsms.php` gated `compose()` — the form — and left
 * `send_individual()`, `send_group()` and `send_class()` open to anyone who
 * could reach the admin area.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Download, Eye, Mail, Send, Smartphone } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { AudiencePicker } from "@/components/shared/audience-picker";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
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
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/services/client";
import { messagingService } from "@/services/messaging";
import type { AudienceSegmentInput, CampaignStatus } from "@/types/messaging";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

const TONE: Record<CampaignStatus, "default" | "secondary" | "outline" | "destructive"> =
  {
    draft: "outline",
    queued: "secondary",
    sending: "secondary",
    sent: "default",
    failed: "destructive",
    cancelled: "outline",
  };

export default function ComposePage() {
  const queryClient = useQueryClient();

  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [segments, setSegments] = useState<AudienceSegmentInput[]>([]);
  const [sendEmail, setSendEmail] = useState(true);
  const [sendSms, setSendSms] = useState(false);
  const [sendInApp, setSendInApp] = useState(true);
  const [draftId, setDraftId] = useState<number | null>(null);

  const channels = useQuery({
    queryKey: ["messaging", "channels"],
    queryFn: () => messagingService.channels(),
  });

  const campaigns = useQuery({
    queryKey: ["messaging", "campaigns"],
    queryFn: () => messagingService.listCampaigns({ page_size: 50 }),
  });

  const preview = useQuery({
    queryKey: ["messaging", "preview", draftId],
    queryFn: () => messagingService.preview(draftId as number),
    enabled: draftId !== null,
  });

  const compose = useMutation({
    mutationFn: () =>
      messagingService.composeCampaign({
        title,
        body,
        segments,
        send_email: sendEmail,
        send_sms: sendSms,
        send_in_app: sendInApp,
      }),
    onSuccess: (campaign) => {
      setDraftId(campaign.id);
      toast.success("Draft saved. Check the preview before sending.");
      void queryClient.invalidateQueries({ queryKey: ["messaging", "campaigns"] });
    },
    onError: (error) => toast.error(message(error, "Could not save that draft.")),
  });

  const send = useMutation({
    mutationFn: (id: number) => messagingService.send(id),
    onSuccess: () => {
      toast.success("Queued. The delivery report will fill in as it sends.");
      setDraftId(null);
      setTitle("");
      setBody("");
      setSegments([]);
      void queryClient.invalidateQueries({ queryKey: ["messaging"] });
    },
    onError: (error) => toast.error(message(error, "Could not send that.")),
  });

  const cancel = useMutation({
    mutationFn: (id: number) => messagingService.cancel(id),
    onSuccess: () => {
      toast.success("Cancelled.");
      void queryClient.invalidateQueries({ queryKey: ["messaging"] });
    },
    onError: (error) => toast.error(message(error, "Could not cancel that.")),
  });

  const rows = campaigns.data?.results ?? [];
  const settings = channels.data;
  const canCompose =
    title.trim() !== "" &&
    body.trim() !== "" &&
    segments.length > 0 &&
    (sendEmail || sendSms || sendInApp);

  return (
    <>
      <PageHeader
        title="Email & SMS"
        description="Send to the school, and see exactly what arrived."
        crumbs={[{ label: "Messages" }, { label: "Email & SMS" }]}
      />

      {settings && (sendEmail && !settings.email_enabled) ? (
        <Card className="mb-6 border-destructive/50">
          <CardContent className="pt-6 text-sm">
            Email is switched off in Channels, so an email send will fail for
            every recipient.
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_26rem]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Sent and drafts</CardTitle>
          </CardHeader>
          <CardContent>
            {campaigns.isLoading ? (
              <TableSkeleton rows={6} columns={5} />
            ) : campaigns.isError ? (
              <ErrorState
                message="Could not load campaigns."
                onRetry={() => campaigns.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="Nothing sent yet"
                description="Compose a message to get started."
              />
            ) : (
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Message</TableHead>
                      <TableHead className="w-32">Channels</TableHead>
                      <TableHead className="w-28">Status</TableHead>
                      <TableHead className="w-32">Sent</TableHead>
                      <TableHead className="w-28" />
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={row.id}>
                        <TableCell>
                          <div className="font-medium">{row.title}</div>
                          <p className="text-xs text-muted-foreground">
                            {row.created_by_name ?? "—"} ·{" "}
                            {row.audience
                              .map(
                                (s) =>
                                  s.role_name ??
                                  s.class_section_name ??
                                  s.kind_display
                              )
                              .join(", ") || "no audience"}
                          </p>
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {row.channels.join(", ")}
                        </TableCell>
                        <TableCell>
                          <Badge variant={TONE[row.status]}>
                            {row.status_display}
                          </Badge>
                        </TableCell>
                        <TableCell className="tabular-figures text-xs text-muted-foreground">
                          {row.completed_at?.slice(0, 10) ?? "—"}
                        </TableCell>
                        <TableCell>
                          <div className="flex gap-1">
                            {row.status === "sent" || row.status === "failed" ? (
                              <Button variant="ghost" size="sm" asChild>
                                <a href={messagingService.reportCsvUrl(row.id)}>
                                  <Download className="size-4" aria-hidden />
                                  <span className="sr-only">
                                    Delivery report for {row.title}
                                  </span>
                                </a>
                              </Button>
                            ) : null}
                            {row.status === "draft" ? (
                              <>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => setDraftId(row.id)}
                                >
                                  <Eye className="size-4" aria-hidden />
                                  <span className="sr-only">
                                    Preview {row.title}
                                  </span>
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  disabled={cancel.isPending}
                                  onClick={() => cancel.mutate(row.id)}
                                >
                                  <Ban className="size-4" aria-hidden />
                                  <span className="sr-only">
                                    Cancel {row.title}
                                  </span>
                                </Button>
                              </>
                            ) : null}
                          </div>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>

        <div className="space-y-6">
          <PermissionGate module="messaging.campaign" action="add">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Compose</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="cm-title">Subject</Label>
                  <Input
                    id="cm-title"
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    disabled={draftId !== null}
                  />
                </div>

                <div className="space-y-2">
                  <Label htmlFor="cm-body">Message</Label>
                  <Textarea
                    id="cm-body"
                    rows={6}
                    value={body}
                    onChange={(event) => setBody(event.target.value)}
                    disabled={draftId !== null}
                  />
                </div>

                <AudiencePicker
                  segments={segments}
                  onChange={setSegments}
                  disabled={draftId !== null}
                />

                <fieldset className="space-y-2">
                  <legend className="text-sm font-medium">Send by</legend>
                  <label className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={sendEmail}
                      disabled={draftId !== null}
                      onCheckedChange={(value) => setSendEmail(value === true)}
                    />
                    <Mail className="size-4" aria-hidden /> Email
                  </label>
                  <label className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={sendSms}
                      disabled={draftId !== null}
                      onCheckedChange={(value) => setSendSms(value === true)}
                    />
                    <Smartphone className="size-4" aria-hidden /> SMS
                    {settings && !settings.sms_enabled ? (
                      <span className="text-xs text-muted-foreground">(off)</span>
                    ) : null}
                  </label>
                  <label className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={sendInApp}
                      disabled={draftId !== null}
                      onCheckedChange={(value) => setSendInApp(value === true)}
                    />
                    In-app
                  </label>
                </fieldset>

                {draftId === null ? (
                  <Button
                    className="w-full"
                    disabled={!canCompose || compose.isPending}
                    onClick={() => compose.mutate()}
                  >
                    Save draft & preview
                  </Button>
                ) : (
                  <Button
                    variant="outline"
                    className="w-full"
                    onClick={() => setDraftId(null)}
                  >
                    Start another
                  </Button>
                )}
              </CardContent>
            </Card>
          </PermissionGate>

          {draftId !== null && preview.data ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Before you send · {preview.data.people} people
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                <ul className="space-y-1">
                  {Object.entries(preview.data.by_channel).map(
                    ([channel, counts]) => (
                      <li key={channel} className="flex justify-between">
                        <span className="capitalize">
                          {channel.replace("_", "-")}
                        </span>
                        <span className="tabular-figures">
                          {counts.reachable} reachable
                          {counts.no_address > 0 ? (
                            <span className="text-muted-foreground">
                              {" "}
                              · {counts.no_address} with no address
                            </span>
                          ) : null}
                        </span>
                      </li>
                    )
                  )}
                </ul>
                <p className="text-xs text-muted-foreground">
                  Each person is counted once, however many segments or children
                  reach them.
                </p>

                <PermissionGate
                  module="messaging.campaign"
                  action="approve"
                  fallback={
                    <p className="text-xs text-muted-foreground">
                      You can prepare this message, but sending it needs approval
                      rights.
                    </p>
                  }
                >
                  <Button
                    className="w-full"
                    disabled={send.isPending}
                    onClick={() => send.mutate(draftId)}
                  >
                    <Send className="size-4" aria-hidden /> Send now
                  </Button>
                </PermissionGate>
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>
    </>
  );
}
