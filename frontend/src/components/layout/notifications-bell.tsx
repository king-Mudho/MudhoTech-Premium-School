"use client";

/**
 * Notifications — the unread badge plus the latest inbox messages.
 *
 * Both endpoints are the user's own data and need no module permission. The
 * count polls every minute; the list loads only when the menu is opened.
 * Opening a message marks it read and takes the user to their inbox.
 */

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, Megaphone, Mail } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { messagingService } from "@/services/messaging";

function timeAgo(iso: string | null): string {
  if (!iso) return "";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return new Date(iso).toLocaleDateString();
}

export function NotificationsBell() {
  const { can } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);

  const unread = useQuery({
    queryKey: ["messages", "unread"],
    queryFn: messagingService.unread,
    refetchInterval: 60_000,
    retry: false,
  });
  const inbox = useQuery({
    queryKey: ["messages", "inbox", "bell"],
    queryFn: () => messagingService.inbox(),
    enabled: open,
    retry: false,
  });

  const markRead = useMutation({
    mutationFn: (id: number) => messagingService.markInboxRead(id),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["messages"] });
    },
  });

  const total = unread.data?.total ?? 0;
  const announcements = unread.data?.announcements ?? 0;
  const items = (Array.isArray(inbox.data) ? inbox.data : [])
    .slice()
    .sort((a, b) => Number(a.is_read) - Number(b.is_read))
    .slice(0, 6);

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" aria-label={total ? `Notifications, ${total} unread` : "Notifications"}>
          <Bell className="size-5" aria-hidden />
          {total > 0 ? (
            <span className="absolute -right-0.5 -top-0.5 grid min-w-4 place-items-center rounded-full bg-destructive px-1 text-[10px] font-semibold leading-4 text-white">
              {total > 99 ? "99+" : total}
            </span>
          ) : null}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-80 p-0">
        <DropdownMenuLabel className="flex items-center justify-between px-3 py-2.5">
          <span className="text-sm font-semibold">Notifications</span>
          {total ? <span className="rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">{total} unread</span> : null}
        </DropdownMenuLabel>
        <DropdownMenuSeparator className="my-0" />

        {announcements > 0 && can("messaging.announcement", "view") ? (
          <DropdownMenuItem asChild className="rounded-none px-3 py-2.5">
            <Link href="/messages/board" className="flex items-center gap-3">
              <span className="grid size-8 place-items-center rounded-md bg-amber-500/10 text-amber-600">
                <Megaphone className="size-4" aria-hidden />
              </span>
              <span className="text-sm">
                {announcements} new {announcements === 1 ? "notice" : "notices"} on the board
              </span>
            </Link>
          </DropdownMenuItem>
        ) : null}

        <div className="max-h-80 overflow-y-auto">
          {inbox.isLoading ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">Loading…</p>
          ) : inbox.isError ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">Messages could not be loaded.</p>
          ) : items.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-muted-foreground">You&apos;re all caught up.</p>
          ) : (
            items.map((item) => (
              <DropdownMenuItem
                key={item.id}
                className="items-start gap-3 rounded-none px-3 py-2.5"
                onSelect={() => {
                  if (!item.is_read) markRead.mutate(item.id);
                  router.push("/messages/inbox");
                }}
              >
                <span className={cn("mt-0.5 grid size-8 shrink-0 place-items-center rounded-md", item.is_read ? "bg-muted text-muted-foreground" : "bg-primary/10 text-primary")}>
                  <Mail className="size-4" aria-hidden />
                </span>
                <span className="min-w-0 flex-1">
                  <span className={cn("block truncate text-sm", !item.is_read && "font-semibold")}>{item.title}</span>
                  <span className="block truncate text-xs text-muted-foreground">{item.body}</span>
                  <span className="block text-[11px] text-muted-foreground/80">{timeAgo(item.sent_at)}</span>
                </span>
                {!item.is_read ? <span className="mt-2 size-2 shrink-0 rounded-full bg-primary" aria-label="Unread" /> : null}
              </DropdownMenuItem>
            ))
          )}
        </div>

        <DropdownMenuSeparator className="my-0" />
        <DropdownMenuItem asChild className="justify-center rounded-none py-2.5 text-sm font-medium text-primary">
          <Link href="/messages/inbox">Open inbox</Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
