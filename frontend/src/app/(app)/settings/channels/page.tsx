"use client";

/**
 * How the school sends, and which events send automatically.
 *
 * ★ There is no credential on this page, because there is no credential in the
 * database. Legacy stored the SMTP password and every SMS gateway API token in
 * plain text and rendered the password straight back into this form — and
 * `Smsconfig.php` gated only `index()`, leaving the six methods that *write*
 * the gateway configuration open to anyone in the admin area.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { ErrorState, TableSkeleton } from "@/components/shared/states";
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
import { ApiError } from "@/services/client";
import { messagingService } from "@/services/messaging";
import { SMS_PROVIDERS, type SmsProvider } from "@/types/messaging";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function ChannelsPage() {
  const queryClient = useQueryClient();
  const [senderId, setSenderId] = useState<string | null>(null);
  const [fromName, setFromName] = useState<string | null>(null);

  const channels = useQuery({
    queryKey: ["messaging", "channels"],
    queryFn: () => messagingService.channels(),
  });

  const rules = useQuery({
    queryKey: ["messaging", "rules"],
    queryFn: () => messagingService.listRules(),
  });

  const save = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      messagingService.updateChannels(payload),
    onSuccess: () => {
      toast.success("Saved.");
      void queryClient.invalidateQueries({ queryKey: ["messaging", "channels"] });
    },
    onError: (error) => toast.error(message(error, "Could not save that.")),
  });

  const saveRule = useMutation({
    mutationFn: ({ id, ...payload }: { id: number } & Record<string, unknown>) =>
      messagingService.updateRule(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["messaging", "rules"] });
    },
    onError: (error) => toast.error(message(error, "Could not save that rule.")),
  });

  const settings = channels.data;
  const ruleRows = rules.data?.results ?? [];
  const provider = SMS_PROVIDERS.find((p) => p.value === settings?.sms_provider);

  return (
    <>
      <PageHeader
        title="Channels & Notifications"
        description="How messages leave the school, and which events send one."
        crumbs={[{ label: "Settings" }, { label: "Channels" }]}
      />

      {channels.isLoading ? (
        <TableSkeleton rows={5} columns={2} />
      ) : channels.isError ? (
        <ErrorState
          message="Could not load channel settings."
          onRetry={() => channels.refetch()}
        />
      ) : settings ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Email</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={settings.email_enabled}
                  onCheckedChange={(value) =>
                    save.mutate({ email_enabled: value === true })
                  }
                />
                Send email
              </label>

              <div className="space-y-2">
                <Label htmlFor="ch-from">Shown as</Label>
                <div className="flex gap-2">
                  <Input
                    id="ch-from"
                    placeholder="Chikafu Primary School"
                    value={fromName ?? settings.email_from_name}
                    onChange={(event) => setFromName(event.target.value)}
                  />
                  <Button
                    variant="outline"
                    disabled={fromName === null || save.isPending}
                    onClick={() => {
                      save.mutate({ email_from_name: fromName });
                      setFromName(null);
                    }}
                  >
                    Save
                  </Button>
                </div>
              </div>

              <p className="text-sm">
                Server:{" "}
                <Badge variant={settings.email_configured ? "default" : "outline"}>
                  {settings.email_configured ? "Configured" : "Not configured"}
                </Badge>
              </p>
              <p className="text-xs text-muted-foreground">
                The mail server, username and password come from the
                environment — <code>EMAIL_HOST</code>,{" "}
                <code>EMAIL_HOST_USER</code>, <code>EMAIL_HOST_PASSWORD</code>.
                They are never stored in the database and never sent to this
                page.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">SMS</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <label className="flex items-center gap-2 text-sm">
                <Checkbox
                  checked={settings.sms_enabled}
                  onCheckedChange={(value) =>
                    save.mutate({ sms_enabled: value === true })
                  }
                />
                Send SMS
              </label>

              <div className="space-y-2">
                <Label htmlFor="ch-provider">Gateway</Label>
                <Select
                  value={settings.sms_provider}
                  onValueChange={(value) =>
                    save.mutate({ sms_provider: value as SmsProvider })
                  }
                >
                  <SelectTrigger id="ch-provider">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {SMS_PROVIDERS.map((option) => (
                      <SelectItem key={option.value} value={option.value}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <p className="text-xs text-muted-foreground">{provider?.hint}</p>
              </div>

              <div className="space-y-2">
                <Label htmlFor="ch-sender">Sender id</Label>
                <div className="flex gap-2">
                  <Input
                    id="ch-sender"
                    value={senderId ?? settings.sms_sender_id}
                    onChange={(event) => setSenderId(event.target.value)}
                  />
                  <Button
                    variant="outline"
                    disabled={senderId === null || save.isPending}
                    onClick={() => {
                      save.mutate({ sms_sender_id: senderId });
                      setSenderId(null);
                    }}
                  >
                    Save
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="text-base">
                Automatic notifications
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="mb-4 text-xs text-muted-foreground">
                Every event listed here has a trigger behind it in the system.
                All start switched off — a school opts in to spending money on
                SMS, and to mailing guardians automatically.
              </p>
              <div className="overflow-x-auto rounded-md border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Event</TableHead>
                      <TableHead className="w-20 text-center">On</TableHead>
                      <TableHead className="w-20 text-center">Email</TableHead>
                      <TableHead className="w-20 text-center">SMS</TableHead>
                      <TableHead className="w-20 text-center">In-app</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {ruleRows.map((rule) => (
                      <TableRow key={rule.id}>
                        <TableCell>{rule.event_display}</TableCell>
                        {(
                          [
                            ["is_active", rule.is_active],
                            ["send_email", rule.send_email],
                            ["send_sms", rule.send_sms],
                            ["send_in_app", rule.send_in_app],
                          ] as const
                        ).map(([field, value]) => (
                          <TableCell key={field} className="text-center">
                            <Checkbox
                              checked={value}
                              aria-label={`${rule.event_display} ${field}`}
                              onCheckedChange={(next) =>
                                saveRule.mutate({
                                  id: rule.id,
                                  [field]: next === true,
                                })
                              }
                            />
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </>
  );
}
