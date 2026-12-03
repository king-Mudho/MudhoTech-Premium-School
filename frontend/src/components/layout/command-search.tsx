"use client";

/**
 * Global search — a command palette over every screen the user may open.
 *
 * Opens with the header button, Ctrl+K / ⌘K, or "/" when not typing. Results
 * come from NAVIGATION filtered by the same permission checks as the sidebar,
 * so search can never offer a page the API would refuse.
 */

import { useRouter } from "next/navigation";
import { CornerDownLeft, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { NAVIGATION } from "@/lib/navigation";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";

type Entry = { label: string; href: string; section: string; icon: (typeof NAVIGATION)[number]["icon"] };

function useAllowedPages(): Entry[] {
  const { can, canAnyInGroup } = useAuth();
  return useMemo(
    () =>
      NAVIGATION.filter((s) => !s.group || canAnyInGroup(s.group)).flatMap((s) =>
        s.items
          .filter((i) => !i.planned && (!i.module || can(i.module, i.action ?? "view")))
          .map((i) => ({ label: i.label, href: i.href, section: s.label, icon: s.icon }))
      ),
    [can, canAnyInGroup]
  );
}

/** Every word must appear in the label or section; label-start matches rank first. */
function rank(entries: Entry[], query: string): Entry[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return entries;
  return entries
    .map((e) => {
      const hay = `${e.label} ${e.section}`.toLowerCase();
      if (!words.every((w) => hay.includes(w))) return null;
      const label = e.label.toLowerCase();
      const score = label.startsWith(words[0]) ? 0 : label.includes(words[0]) ? 1 : 2;
      return { e, score };
    })
    .filter((x): x is { e: Entry; score: number } => x !== null)
    .sort((a, b) => a.score - b.score)
    .map((x) => x.e);
}

export function CommandSearch() {
  const router = useRouter();
  const pages = useAllowedPages();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const listRef = useRef<HTMLUListElement>(null);

  const results = useMemo(() => rank(pages, query).slice(0, 12), [pages, query]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      const typing = !!target && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
      if ((event.key === "k" || event.key === "K") && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        setOpen((o) => !o);
      } else if (event.key === "/" && !typing) {
        event.preventDefault();
        setOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function changeOpen(next: boolean) {
    setOpen(next);
    if (!next) {
      setQuery("");
      setActive(0);
    }
  }

  function go(entry: Entry | undefined) {
    if (!entry) return;
    changeOpen(false);
    router.push(entry.href);
  }

  function onInputKey(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, results.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(results[active]);
    }
  }

  return (
    <>
      <Button
        variant="outline"
        size="sm"
        onClick={() => setOpen(true)}
        className="h-9 gap-2 text-muted-foreground min-w-0 sm:w-56 sm:shrink sm:justify-start xl:w-72"
        aria-label="Search pages"
      >
        <Search className="size-4" aria-hidden />
        <span className="hidden flex-1 text-start sm:inline">Search…</span>
        <kbd className="hidden rounded border bg-muted px-1.5 font-sans text-[10px] font-medium sm:inline">Ctrl K</kbd>
      </Button>

      <Dialog open={open} onOpenChange={changeOpen}>
        <DialogContent showCloseButton={false} className="top-[15%] translate-y-0 gap-0 p-0 sm:max-w-lg">
          <DialogTitle className="sr-only">Search pages</DialogTitle>
          <div className="flex items-center gap-2 border-b px-4">
            <Search className="size-4 text-muted-foreground" aria-hidden />
            <input
              autoFocus
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setActive(0);
              }}
              onKeyDown={onInputKey}
              placeholder="Search pages — learners, invoices, timetable…"
              aria-label="Search pages"
              role="combobox"
              aria-expanded
              aria-controls="command-search-results"
              aria-activedescendant={results[active] ? `command-search-${active}` : undefined}
              className="h-12 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
            />
            <kbd className="rounded border bg-muted px-1.5 text-[10px] text-muted-foreground">Esc</kbd>
          </div>

          <ul ref={listRef} id="command-search-results" role="listbox" className="max-h-80 overflow-y-auto p-2">
            {results.length === 0 ? (
              <li className="px-3 py-8 text-center text-sm text-muted-foreground">No pages match “{query}”.</li>
            ) : (
              results.map((entry, index) => {
                const Icon = entry.icon;
                return (
                  <li
                    key={entry.href}
                    id={`command-search-${index}`}
                    data-index={index}
                    role="option"
                    aria-selected={index === active}
                    onMouseMove={() => setActive(index)}
                    onClick={() => go(entry)}
                    className={cn(
                      "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm",
                      index === active ? "bg-accent text-accent-foreground" : "text-foreground"
                    )}
                  >
                    <span className="grid size-8 place-items-center rounded-md bg-primary/10 text-primary">
                      <Icon className="size-4" aria-hidden />
                    </span>
                    <span className="flex-1">
                      <span className="block font-medium">{entry.label}</span>
                      <span className="block text-xs text-muted-foreground">{entry.section}</span>
                    </span>
                    {index === active ? <CornerDownLeft className="size-3.5 text-muted-foreground" aria-hidden /> : null}
                  </li>
                );
              })
            )}
          </ul>
          <p className="border-t px-4 py-2 text-[11px] text-muted-foreground">↑ ↓ to move · Enter to open · only pages your account can use are listed</p>
        </DialogContent>
      </Dialog>
    </>
  );
}
