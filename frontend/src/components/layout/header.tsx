"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays, KeyRound, LogOut, Menu, Printer, User } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { CommandSearch } from "@/components/layout/command-search";
import { NotificationsBell } from "@/components/layout/notifications-bell";
import { QuickActions } from "@/components/layout/quick-actions";
import { SidebarContent } from "@/components/layout/sidebar";
import { KnowledgeAssistant } from "@/features/knowledge/knowledge-assistant";
import { useAuth } from "@/providers/auth-provider";
import { settingsService } from "@/services/settings";

function AcademicContextBadge() {
  const { data } = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
    staleTime: 5 * 60_000,
  });

  const year = data?.academic_year?.name;
  const term = data?.academic_term?.name;
  if (!year) return null;

  return (
    <span className="hidden items-center gap-1.5 rounded-full border border-border bg-card px-3 py-1 text-xs font-medium text-muted-foreground lg:inline-flex">
      <CalendarDays className="size-3.5 text-primary" aria-hidden />
      <span className="text-foreground">{year}</span>
      {term ? <span className="text-muted-foreground/70">·</span> : null}
      {term ? term : null}
    </span>
  );
}

export function Header() {
  const { user, logout } = useAuth();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);

  const initials =
    (user?.first_name?.[0] ?? user?.username?.[0] ?? "?").toUpperCase() +
    (user?.last_name?.[0] ?? "").toUpperCase();

  async function handleLogout() {
    try {
      await logout();
      router.push("/login");
    } catch {
      toast.error("Could not sign out. Check your connection and try again.");
    }
  }

  return (
    <header className="app-header sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-border bg-background/80 px-4 backdrop-blur-md sm:px-6">
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetTrigger asChild>
          <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open navigation">
            <Menu className="size-5" aria-hidden />
          </Button>
        </SheetTrigger>
        <SheetContent side="left" className="w-64 p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SidebarContent onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <CommandSearch />

      <div className="flex-1" />

      <AcademicContextBadge />
      <KnowledgeAssistant />
      <Button variant="ghost" size="icon" className="hidden sm:inline-flex" onClick={() => window.print()} aria-label="Print current page" title="Print page"><Printer className="size-4" aria-hidden /></Button>
      <QuickActions />
      <NotificationsBell />

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            className="h-9 gap-2 px-1.5 pe-2.5"
            aria-label="Account menu"
          >
            <span className="grid size-7 place-items-center rounded-full bg-primary text-[0.7rem] font-semibold text-primary-foreground ring-2 ring-primary/15">
              {initials}
            </span>
            <span className="hidden text-sm font-medium xl:inline">
              {user?.full_name}
            </span>
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-56">
          <DropdownMenuLabel className="font-normal">
            <p className="text-sm font-medium">{user?.full_name}</p>
            <p className="text-xs text-muted-foreground">
              {user?.roles.map((r) => r.name).join(", ") || "No role assigned"}
            </p>
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem asChild>
            <Link href="/account/profile">
              <User className="size-4" aria-hidden /> Profile
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link href="/account/password">
              <KeyRound className="size-4" aria-hidden /> Change password
            </Link>
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={handleLogout} variant="destructive">
            <LogOut className="size-4" aria-hidden /> Sign out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}
