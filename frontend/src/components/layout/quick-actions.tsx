"use client";

/**
 * Quick actions — shortcuts to the screens where everyday records are created.
 *
 * Each action needs `add` on the same module its screen is gated by, so the
 * menu only offers work the user can actually do. Modules are read from
 * NAVIGATION by href, so a permission change there is picked up here.
 */

import Link from "next/link";
import {
  BookOpen,
  ClipboardCheck,
  DoorOpen,
  Plus,
  ReceiptText,
  Send,
  UserPlus,
  Wallet,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { NAVIGATION } from "@/lib/navigation";
import { useAuth } from "@/providers/auth-provider";

const ACTIONS: { label: string; hint: string; href: string; icon: LucideIcon }[] = [
  { label: "Take attendance", hint: "Mark today's register", href: "/attendance/learners", icon: ClipboardCheck },
  { label: "Add a learner", hint: "Admit a new learner", href: "/learners", icon: UserPlus },
  { label: "Set homework", hint: "Assign work to a class", href: "/homework", icon: BookOpen },
  { label: "Raise an invoice", hint: "Bill a learner", href: "/billing/invoices", icon: ReceiptText },
  { label: "Record a payment", hint: "Issue a receipt", href: "/billing/receipts", icon: Wallet },
  { label: "Send a message", hint: "Email or SMS", href: "/messages/compose", icon: Send },
  { label: "Log a visitor", hint: "Front desk visitor book", href: "/helpdesk/visitors", icon: DoorOpen },
];

const MODULE_BY_HREF = new Map(
  NAVIGATION.flatMap((s) => s.items.map((i) => [i.href, { module: i.module, group: s.group }] as const))
);

export function QuickActions() {
  const { can, canAnyInGroup } = useAuth();

  const allowed = ACTIONS.filter((a) => {
    const nav = MODULE_BY_HREF.get(a.href);
    if (!nav?.module) return false;
    return can(nav.module, "add") && (!nav.group || canAnyInGroup(nav.group));
  });

  if (!allowed.length) return null;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button size="sm" className="h-9 gap-1.5" aria-label="Quick actions">
          <Plus className="size-4" aria-hidden />
          <span className="hidden lg:inline">Quick actions</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Create or record</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {allowed.map((action) => {
          const Icon = action.icon;
          return (
            <DropdownMenuItem key={action.href} asChild>
              <Link href={action.href} className="flex items-center gap-3 py-2">
                <span className="grid size-8 place-items-center rounded-md bg-primary/10 text-primary">
                  <Icon className="size-4" aria-hidden />
                </span>
                <span>
                  <span className="block text-sm font-medium">{action.label}</span>
                  <span className="block text-xs text-muted-foreground">{action.hint}</span>
                </span>
              </Link>
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
