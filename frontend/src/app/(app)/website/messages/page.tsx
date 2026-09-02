"use client";

/**
 * The moderation queue.
 *
 * ★ Nothing here has touched the Front Office. Legacy's public form called
 * `Visitors_model->add()` and `complaint_Model->add()` **directly from an
 * anonymous POST**, writing into the school's internal visitor book and
 * complaint register with no rate limit, no verification and no moderation.
 *
 * Accepting a message is what creates an enquiry or a complaint, and it is a
 * named person's act.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { PermissionGate } from "@/components/shared/permission-gate";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ApiError } from "@/services/client";
import { websiteService } from "@/services/website";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function WebsiteMessagesPage() {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("new");

  const messages = useQuery({
    queryKey: ["website", "messages", status],
    queryFn: () =>
      websiteService.listMessages({
        status: status === "all" ? undefined : status,
        page_size: 50,
      }),
  });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["website"] });
  }

  const accept = useMutation({
    mutationFn: (id: number) => websiteService.acceptMessage(id),
    onSuccess: (row) => {
      toast.success(
        row.kind === "complaint"
          ? "Logged as a complaint in the Front Office."
          : "Logged as an enquiry in the Front Office."
      );
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not accept that.")),
  });

  const spam = useMutation({
    mutationFn: (id: number) => websiteService.markSpam(id),
    onSuccess: () => {
      toast.success("Dismissed. Nothing was created.");
      refresh();
    },
    onError: (error) => toast.error(message(error, "Could not dismiss that.")),
  });

  const rows = messages.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Website Messages"
        description="What the public sent, waiting for somebody to decide."
        crumbs={[{ label: "Website" }, { label: "Messages" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-2">
              <Label htmlFor="wm-status">Show</Label>
              <Select value={status} onValueChange={setStatus}>
                <SelectTrigger id="wm-status" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="new">Waiting</SelectItem>
                  <SelectItem value="accepted">Accepted</SelectItem>
                  <SelectItem value="spam">Dismissed</SelectItem>
                  <SelectItem value="all">All</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {messages.isLoading ? (
            <TableSkeleton rows={5} columns={3} />
          ) : messages.isError ? (
            <ErrorState
              message="Could not load messages."
              onRetry={() => messages.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing waiting"
              description="Messages from the public contact form appear here."
            />
          ) : (
            <ul className="space-y-3">
              {rows.map((row) => (
                <li key={row.id} className="rounded-md border p-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h3 className="font-medium">
                        {row.subject || row.kind_display}
                      </h3>
                      <p className="text-xs text-muted-foreground">
                        {row.name}
                        {row.email ? ` · ${row.email}` : null}
                        {row.phone ? ` · ${row.phone}` : null}
                        {" · "}
                        {row.created_at.slice(0, 16).replace("T", " ")}
                        {row.ip_address ? ` · ${row.ip_address}` : null}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      <Badge variant="secondary">{row.kind_display}</Badge>
                      <Badge
                        variant={
                          row.status === "accepted"
                            ? "default"
                            : row.status === "spam"
                              ? "outline"
                              : "destructive"
                        }
                      >
                        {row.status_display}
                      </Badge>
                    </div>
                  </div>

                  <p className="mt-3 whitespace-pre-wrap text-sm">
                    {row.message}
                  </p>

                  {row.status === "new" ? (
                    <div className="mt-3 flex flex-wrap gap-2">
                      <PermissionGate module="website.contact" action="approve">
                        <Button
                          size="sm"
                          disabled={accept.isPending}
                          onClick={() => accept.mutate(row.id)}
                        >
                          <Check className="size-4" aria-hidden /> Accept into
                          Front Office
                        </Button>
                      </PermissionGate>
                      <PermissionGate module="website.contact" action="change">
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={spam.isPending}
                          onClick={() => spam.mutate(row.id)}
                        >
                          <ShieldAlert className="size-4" aria-hidden /> Dismiss
                        </Button>
                      </PermissionGate>
                    </div>
                  ) : row.status === "accepted" ? (
                    <p className="mt-3 text-xs text-muted-foreground">
                      Accepted by {row.handled_by_name ?? "—"} ·{" "}
                      {row.enquiry
                        ? `Enquiry #${row.enquiry}`
                        : row.complaint
                          ? `Complaint #${row.complaint}`
                          : ""}
                    </p>
                  ) : (
                    <p className="mt-3 text-xs text-muted-foreground">
                      Dismissed by {row.handled_by_name ?? "—"}. Nothing was
                      created.
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}

          <p className="text-xs text-muted-foreground">
            Nothing on this page has reached the Front Office. Accepting a
            message is what creates the enquiry or complaint, and your name goes
            on it.
          </p>
        </CardContent>
      </Card>
    </>
  );
}
