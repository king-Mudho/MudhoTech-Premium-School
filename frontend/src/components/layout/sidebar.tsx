"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMemo, useState } from "react";
import { ChevronRight, GraduationCap } from "lucide-react";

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

const rowBase =
  "group/nav flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors";

function SectionBlock({
  section,
  pathname,
  onNavigate,
}: {
  section: NavSection;
  pathname: string;
  onNavigate?: () => void;
}) {
  const containsActive = section.items.some((item) =>
    pathname.startsWith(item.href)
  );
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
          rowBase,
          "relative text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
          active &&
            "bg-sidebar-accent text-sidebar-accent-foreground before:absolute before:inset-y-1.5 before:-left-3 before:w-1 before:rounded-full before:bg-sidebar-primary"
        )}
      >
        <Icon
          className={cn(
            "size-4 shrink-0 text-sidebar-foreground/55 transition-colors group-hover/nav:text-sidebar-foreground/80",
            active && "text-sidebar-primary"
          )}
          aria-hidden
        />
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
          rowBase,
          "w-full text-sidebar-foreground/75 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
          containsActive && !open && "text-sidebar-foreground"
        )}
      >
        <Icon
          className={cn(
            "size-4 shrink-0 text-sidebar-foreground/55 transition-colors group-hover/nav:text-sidebar-foreground/80",
            containsActive && "text-sidebar-primary/90"
          )}
          aria-hidden
        />
        <span className="flex-1 text-start">{section.label}</span>
        <ChevronRight
          className={cn(
            "size-3.5 text-sidebar-foreground/40 transition-transform",
            open && "rotate-90"
          )}
          aria-hidden
        />
      </button>

      {open ? (
        <ul className="relative mt-0.5 ms-[1.35rem] space-y-0.5 border-s border-sidebar-border ps-3">
          {section.items.map((item) => {
            const active = pathname === item.href;
            if (item.planned) {
              return (
                <li key={item.href}>
                  <span
                    title="Coming soon"
                    aria-disabled="true"
                    className="flex cursor-not-allowed items-center justify-between rounded-md px-2.5 py-1.5 text-[0.8125rem] text-sidebar-foreground/35"
                  >
                    {item.label}
                    <span className="text-[10px] uppercase tracking-wide">
                      soon
                    </span>
                  </span>
                </li>
              );
            }
            return (
              <li key={item.href} className="relative">
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "block rounded-md px-2.5 py-1.5 text-[0.8125rem] transition-colors",
                    "text-sidebar-foreground/65 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                    active &&
                      "bg-sidebar-accent font-medium text-sidebar-accent-foreground before:absolute before:-left-3 before:top-1/2 before:h-4 before:w-px before:-translate-y-1/2 before:bg-sidebar-primary"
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
      <div className="flex items-center gap-2.5 px-4 py-4">
        <div className="grid size-9 shrink-0 place-items-center rounded-lg bg-sidebar-primary/15 ring-1 ring-inset ring-sidebar-primary/25">
          <GraduationCap className="size-5 text-sidebar-primary" aria-hidden />
        </div>
        <div className="leading-tight">
          <p className="text-sm font-semibold tracking-tight">MudhoTech</p>
          <p className="text-[0.6875rem] font-medium uppercase tracking-wider text-sidebar-foreground/45">
            Premium School
          </p>
        </div>
      </div>

      <nav
        aria-label="Main"
        className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-4 [scrollbar-width:thin]"
      >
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
    <aside className="hidden w-64 shrink-0 border-e border-sidebar-border bg-sidebar md:block">
      <div className="sticky top-0 h-dvh">
        <SidebarContent />
      </div>
    </aside>
  );
}
