"use client";

/**
 * Messages addressed to you.
 *
 * Needs no module permission: the server filters everything here to the person
 * asking, so your own messages are yours whatever else you hold.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Mail, MailOpen } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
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
import { messagingService } from "@/services/messaging";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function InboxPage() {
  const queryClient = useQueryClient();
  const [filter, setFilter] = useState("all");

  const inbox = useQuery({
    queryKey: ["messaging", "inbox", filter],
    queryFn: () =>
      messagingService.inbox(filter === "unread" ? { unread: "true" } : undefined),
  });

  const unread = useQuery({
    queryKey: ["messaging", "unread"],
    queryFn: () => messagingService.unread(),
  });

  const markRead = useMutation({
    mutationFn: (id: number) => messagingService.markInboxRead(id),
    onSuccess: () =>
      void queryClient.invalidateQueries({ queryKey: ["messaging"] }),
    onError: (error) => toast.error(message(error, "Could not mark that read.")),
  });

  const rows = inbox.data ?? [];

  return (
    <>
      <PageHeader
        title="My Messages"
        description="Messages the school has sent you."
        crumbs={[{ label: "Messages" }, { label: "My Messages" }]}
      />

      <Card>
        <CardContent className="space-y-4 pt-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="space-y-2">
              <Label htmlFor="ib-filter">Show</Label>
              <Select value={filter} onValueChange={setFilter}>
                <SelectTrigger id="ib-filter" className="w-40">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="unread">Unread only</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {unread.data ? (
              <p className="text-sm text-muted-foreground">
                {unread.data.messages} unread message
                {unread.data.messages === 1 ? "" : "s"} ·{" "}
                {unread.data.announcements} unread notice
                {unread.data.announcements === 1 ? "" : "s"}
              </p>
            ) : null}
          </div>

          {inbox.isLoading ? (
            <TableSkeleton rows={5} columns={2} />
          ) : inbox.isError ? (
            <ErrorState
              message="Could not load your messages."
              onRetry={() => inbox.refetch()}
            />
          ) : rows.length === 0 ? (
            <EmptyState
              title="Nothing here"
              description={
                filter === "unread"
                  ? "You have read everything."
                  : "Messages sent to you appear here."
              }
            />
          ) : (
            <ul className="space-y-3">
              {rows.map((row) => (
                <li key={row.id} className="rounded-md border p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="flex items-center gap-2 font-medium">
                      {row.is_read ? (
                        <MailOpen
                          className="size-4 text-muted-foreground"
                          aria-hidden
                        />
                      ) : (
                        <Mail className="size-4" aria-hidden />
                      )}
                      {row.title}
                    </h3>
                    {row.is_read ? null : <Badge>New</Badge>}
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {row.sent_at?.slice(0, 16).replace("T", " ") ?? "—"}
                  </p>
                  <div
                    className="prose prose-sm mt-3 max-w-none dark:prose-invert"
                    dangerouslySetInnerHTML={{ __html: row.body }}
                  />
                  {row.is_read ? null : (
                    <Button
                      className="mt-3"
                      variant="outline"
                      size="sm"
                      disabled={markRead.isPending}
                      onClick={() => markRead.mutate(row.id)}
                    >
                      <Check className="size-4" aria-hidden /> Mark read
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </>
  );
}
