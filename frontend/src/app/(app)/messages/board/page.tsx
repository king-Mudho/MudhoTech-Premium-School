"use client";

/**
 * The notice board.
 *
 * ★ A notice is visible inside its publish window and to the people it was
 * posted to — both decided on the server, in one query. Legacy selected every
 * row in the table and filtered in PHP, with the line that set `createdby_name`
 * sitting *outside* the visibility branch, so a notice the reader could not see
 * still produced its entry in the list.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Check, Eye, Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { AudiencePicker } from "@/components/shared/audience-picker";
import { PermissionGate } from "@/components/shared/permission-gate";
import {
  EmptyState,
  ErrorState,
  TableSkeleton,
} from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/services/client";
import { messagingService } from "@/services/messaging";
import type { AudienceSegmentInput } from "@/types/messaging";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

export default function NoticeBoardPage() {
  const queryClient = useQueryClient();

  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [segments, setSegments] = useState<AudienceSegmentInput[]>([]);
  const [publishFrom, setPublishFrom] = useState("");
  const [publishUntil, setPublishUntil] = useState("");
  const [showing, setShowing] = useState<number | null>(null);

  const announcements = useQuery({
    queryKey: ["messaging", "announcements"],
    queryFn: () => messagingService.listAnnouncements({ page_size: 50 }),
  });

  const readership = useQuery({
    queryKey: ["messaging", "readership", showing],
    queryFn: () => messagingService.readership(showing as number),
    enabled: showing !== null,
  });

  const post = useMutation({
    mutationFn: () =>
      messagingService.postAnnouncement({
        title,
        body,
        segments,
        publish_from: publishFrom || undefined,
        publish_until: publishUntil || null,
      }),
    onSuccess: (announcement) => {
      toast.success(`"${announcement.title}" posted.`);
      setTitle("");
      setBody("");
      setSegments([]);
      setPublishFrom("");
      setPublishUntil("");
      void queryClient.invalidateQueries({ queryKey: ["messaging"] });
    },
    onError: (error) =>
      toast.error(message(error, "Could not post that notice.")),
  });

  const markRead = useMutation({
    mutationFn: (id: number) => messagingService.markAnnouncementRead(id),
    onSuccess: () =>
      void queryClient.invalidateQueries({ queryKey: ["messaging"] }),
    onError: (error) =>
      toast.error(message(error, "Could not mark that read.")),
  });

  const withdraw = useMutation({
    mutationFn: (id: number) => messagingService.withdrawAnnouncement(id),
    onSuccess: () => {
      toast.success("Notice taken down.");
      void queryClient.invalidateQueries({ queryKey: ["messaging"] });
    },
    onError: (error) =>
      toast.error(message(error, "Could not take that down.")),
  });

  const rows = announcements.data?.results ?? [];
  const canPost =
    title.trim() !== "" && body.trim() !== "" && segments.length > 0;

  return (
    <>
      <PageHeader
        title="Notice Board"
        description="What the school has posted, and who it was posted to."
        crumbs={[{ label: "Messages" }, { label: "Notice Board" }]}
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <Card>
          <CardContent className="space-y-4 pt-6">
            {announcements.isLoading ? (
              <TableSkeleton rows={6} columns={3} />
            ) : announcements.isError ? (
              <ErrorState
                message="Could not load the board."
                onRetry={() => announcements.refetch()}
              />
            ) : rows.length === 0 ? (
              <EmptyState
                title="Nothing on the board"
                description="Notices posted to you appear here."
              />
            ) : (
              <ul className="space-y-3">
                {rows.map((row) => (
                  <li key={row.id} className="rounded-md border p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="font-medium">
                          {row.title}
                          {row.is_read === false ? (
                            <Badge className="ms-2" variant="default">
                              New
                            </Badge>
                          ) : null}
                        </h3>
                        <p className="text-xs text-muted-foreground">
                          {row.posted_by_name ?? "—"} · {row.notice_date}
                          {row.publish_until
                            ? ` · until ${row.publish_until}`
                            : null}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {row.is_published ? null : (
                          <Badge variant="outline">
                            {row.is_active ? "Scheduled" : "Withdrawn"}
                          </Badge>
                        )}
                        {row.audience.map((segment) => (
                          <Badge key={segment.id} variant="secondary">
                            {segment.role_name ??
                              segment.class_section_name ??
                              segment.kind_display}
                          </Badge>
                        ))}
                      </div>
                    </div>

                    <div
                      className="prose prose-sm mt-3 max-w-none dark:prose-invert"
                      dangerouslySetInnerHTML={{ __html: row.body }}
                    />

                    <div className="mt-3 flex flex-wrap gap-2">
                      {row.is_read === false ? (
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={markRead.isPending}
                          onClick={() => markRead.mutate(row.id)}
                        >
                          <Check className="size-4" aria-hidden /> Mark read
                        </Button>
                      ) : null}
                      {row.can_manage ? (
                        <>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setShowing(row.id)}
                          >
                            <Eye className="size-4" aria-hidden /> Readership
                          </Button>
                          {row.is_active ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={withdraw.isPending}
                              onClick={() => withdraw.mutate(row.id)}
                            >
                              <Ban className="size-4" aria-hidden /> Take down
                            </Button>
                          ) : null}
                        </>
                      ) : null}
                    </div>

                    {showing === row.id && readership.data ? (
                      <p className="mt-2 text-xs text-muted-foreground">
                        Read by {readership.data.read} of{" "}
                        {readership.data.with_logins} (
                        {readership.data.read_pct}%).
                        {readership.data.audience >
                        readership.data.with_logins ? (
                          <>
                            {" "}
                            {readership.data.audience -
                              readership.data.with_logins}{" "}
                            of the audience have no login.
                          </>
                        ) : null}
                      </p>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <PermissionGate module="messaging.announcement" action="add">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Post a notice</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="nb-title">Title</Label>
                <Input
                  id="nb-title"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="nb-body">Notice</Label>
                <Textarea
                  id="nb-body"
                  rows={6}
                  value={body}
                  onChange={(event) => setBody(event.target.value)}
                />
              </div>

              <AudiencePicker segments={segments} onChange={setSegments} />

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <Label htmlFor="nb-from">Show from</Label>
                  <Input
                    id="nb-from"
                    type="date"
                    value={publishFrom}
                    onChange={(event) => setPublishFrom(event.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="nb-until">Show until</Label>
                  <Input
                    id="nb-until"
                    type="date"
                    value={publishUntil}
                    onChange={(event) => setPublishUntil(event.target.value)}
                  />
                </div>
              </div>
              <p className="text-xs text-muted-foreground">
                A notice is not shown before its start date, or after its end
                date.
              </p>

              <Button
                className="w-full"
                disabled={!canPost || post.isPending}
                onClick={() => post.mutate()}
              >
                <Plus className="size-4" aria-hidden /> Post
              </Button>
            </CardContent>
          </Card>
        </PermissionGate>
      </div>
    </>
  );
}
