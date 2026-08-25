"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMemo, useState } from "react";
import { ChevronDown, GraduationCap } from "lucide-react";

import { NAVIGATION, type NavSection } from "@/lib/navigation";
import { useAuth } from "@/providers/auth-provider";
import { cn } from "@/lib/utils";

function useVisibleNavigation() {
  const { can, canAnyInGroup } = useAuth();

  return useMemo(() => {
    return NAVIGATION.map((section) => {
      const items = section.items.filter(
        (item) => !item.module || can(item.module, item.action ?? "view")
      );
      return { ...section, items };
    }).filter((section) => {
      if (section.items.length === 0) return false;
      if (section.group) return canAnyInGroup(section.group);
      return true;
    });
  }, [can, canAnyInGroup]);
}

function SectionBlock({
  section,
  pathname,
  onNavigate,
}: {
  section: NavSection;
  pathname: string;
  onNavigate?: () => void;
}) {
  const containsActive = section.items.some((item) => pathname.startsWith(item.href));
  const [open, setOpen] = useState(containsActive);
  const Icon = section.icon;
  const single = section.items.length === 1 && !section.group;

  if (single) {
    const item = section.items[0];
    const active = pathname === item.href;
    return (
      <Link
        href={item.href}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
          "text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
          active && "bg-sidebar-primary/15 text-sidebar-primary-foreground"
        )}
      >
        <Icon className="size-4 shrink-0" aria-hidden />
        {section.label}
      </Link>
    );
  }

  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className={cn(
          "flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
          "text-sidebar-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
        )}
      >
        <Icon className="size-4 shrink-0" aria-hidden />
        <span className="flex-1 text-start">{section.label}</span>
        <ChevronDown
          className={cn("size-4 transition-transform", open && "rotate-180")}
          aria-hidden
        />
      </button>

      {open ? (
        <ul className="mt-1 space-y-0.5 ps-9">
          {section.items.map((item) => {
            const active = pathname === item.href;
            if (item.planned) {
              return (
                <li key={item.href}>
                  <span
                    title="Coming soon"
                    aria-disabled="true"
                    className="flex cursor-not-allowed items-center justify-between rounded-md px-3 py-1.5 text-sm text-sidebar-foreground/40"
                  >
                    {item.label}
                    <span className="text-[10px] uppercase tracking-wide">soon</span>
                  </span>
                </li>
              );
            }
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "block rounded-md px-3 py-1.5 text-sm transition-colors",
                    "text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    active &&
                      "bg-sidebar-primary/20 font-medium text-sidebar-primary-foreground"
                  )}
                >
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const sections = useVisibleNavigation();

  return (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div className="flex items-center gap-2 border-b border-sidebar-border px-4 py-4">
        <div className="grid size-9 place-items-center rounded-md bg-sidebar-primary/20">
          <GraduationCap className="size-5 text-sidebar-primary" aria-hidden />
        </div>
        <div className="leading-tight">
          <p className="text-sm font-semibold">MudhoTech</p>
          <p className="text-xs text-sidebar-foreground/60">Premium School</p>
        </div>
      </div>

      <nav aria-label="Main" className="flex-1 space-y-1 overflow-y-auto p-3">
        {sections.map((section) => (
          <SectionBlock
            key={section.label}
            section={section}
            pathname={pathname}
            onNavigate={onNavigate}
          />
        ))}
      </nav>
    </div>
  );
}

export function Sidebar() {
  return (
    <aside className="hidden w-64 shrink-0 border-e border-sidebar-border md:block">
      <div className="sticky top-0 h-dvh">
        <SidebarContent />
      </div>
    </aside>
  );
}
