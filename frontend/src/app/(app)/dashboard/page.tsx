"use client";

/**
 * School pulse — the leadership landing page.
 *
 * One hero summarising how much of the school is reporting, then one card per
 * module built from the analytics KPIs. Every figure still comes from
 * `/analytics/dashboard/`, already filtered by the viewer's module permissions;
 * this page only groups and presents it. Service status comes from the public
 * `/health/` check.
 */

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Banknote,
  CalendarDays,
  ClipboardCheck,
  FileBadge,
  Gavel,
  GraduationCap,
  ReceiptText,
  RefreshCw,
  TrendingUp,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { ErrorState } from "@/components/shared/states";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { NAVIGATION } from "@/lib/navigation";
import { formatDecimal } from "@/lib/format-decimal.mjs";
import { cn } from "@/lib/utils";
import { Globe } from "@/components/illustrations/globe";
import { DashboardCharts } from "@/features/analytics/dashboard-charts";
import { useAuth } from "@/providers/auth-provider";
import { analyticsService } from "@/services/analytics";
import { api } from "@/services/client";
import { settingsService } from "@/services/settings";
import type { Kpi } from "@/types/analytics";

// ------------------------------------------------------------------ modules

type ModuleArea = {
  key: string;
  label: string;
  eyebrow: string;
  icon: LucideIcon;
  /** Accent used for the icon chip and progress bars. */
  accent: string;
  bar: string;
  href: string;
  /** Module permission that gates the "Open" link. */
  linkModule: string;
};

/** Keyed by the part of the KPI `module` before the dot. */
const AREAS: Record<string, ModuleArea> = {
  learners: { key: "learners", label: "Learners", eyebrow: "Enrolment", icon: GraduationCap, accent: "bg-sky-500/10 text-sky-600 dark:text-sky-400", bar: "bg-sky-500", href: "/learners", linkModule: "learners.learner" },
  attendance: { key: "attendance", label: "Attendance", eyebrow: "Daily registers", icon: ClipboardCheck, accent: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400", bar: "bg-emerald-500", href: "/attendance/learners", linkModule: "attendance.learner" },
  billing: { key: "billing", label: "Fees and billing", eyebrow: "Finance", icon: ReceiptText, accent: "bg-teal-500/10 text-teal-600 dark:text-teal-400", bar: "bg-teal-500", href: "/billing/invoices", linkModule: "billing.invoice" },
  examinations: { key: "examinations", label: "Examinations", eyebrow: "Academic results", icon: FileBadge, accent: "bg-indigo-500/10 text-indigo-600 dark:text-indigo-400", bar: "bg-indigo-500", href: "/examinations/exams", linkModule: "examinations.exam" },
  discipline: { key: "discipline", label: "Discipline", eyebrow: "Pastoral care", icon: Gavel, accent: "bg-rose-500/10 text-rose-600 dark:text-rose-400", bar: "bg-rose-500", href: "/discipline/log", linkModule: "discipline.report" },
};
const AREA_ORDER = ["learners", "attendance", "billing", "examinations", "discipline"];

const FALLBACK_AREA: Omit<ModuleArea, "key" | "label"> = {
  eyebrow: "Module",
  icon: Activity,
  accent: "bg-muted text-muted-foreground",
  bar: "bg-primary",
  href: "/reports",
  linkModule: "",
};

function areaFor(kpi: Kpi): ModuleArea {
  const key = kpi.module.split(".")[0];
  return AREAS[key] ?? { ...FALLBACK_AREA, key, label: key.charAt(0).toUpperCase() + key.slice(1) };
}

function formatKpi(kpi: Kpi): string {
  if (kpi.value === null) return "—";
  if (kpi.unit === "money") return formatDecimal(kpi.value);
  const n = Number(kpi.value);
  if (kpi.unit === "percent") return `${n.toFixed(1)}%`;
  return n.toLocaleString();
}

function percentOf(kpi: Kpi): number | null {
  if (kpi.unit !== "percent" || kpi.value === null) return null;
  const n = Number(kpi.value);
  return Number.isFinite(n) ? Math.max(0, Math.min(100, n)) : null;
}

// ------------------------------------------------------------------ health

type Health = { status: string; checks: Record<string, string> };

const SERVICE_LABEL: Record<string, string> = { database: "Database", redis: "Cache and queue" };

// ------------------------------------------------------------------ quick links

const LINK_ICON: Record<string, LucideIcon> = {
  "/learners": Users,
  "/attendance/learners": ClipboardCheck,
  "/billing/invoices": ReceiptText,
  "/examinations/exams": FileBadge,
  "/finance/trial-balance": Banknote,
  "/messages/inbox": ArrowRight,
  "/staff": Users,
  "/reports": TrendingUp,
};

/** A handful of first-level destinations the user can actually open. */
function useQuickLinks() {
  const { can, canAnyInGroup } = useAuth();
  const flat = NAVIGATION.flatMap((s) => s.items.map((i) => ({ ...i, group: s.group, section: s.label })));
  return Object.keys(LINK_ICON)
    .map((href) => flat.find((i) => i.href === href))
    .filter(
      (i): i is NonNullable<typeof i> =>
        !!i && (!i.module || can(i.module, i.action ?? "view")) && (!i.group || canAnyInGroup(i.group))
    )
    .slice(0, 6);
}

// ------------------------------------------------------------------ page

export default function DashboardPage() {
  const { user, can } = useAuth();

  const context = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext });
  const school = useQuery({ queryKey: ["settings", "school"], queryFn: settingsService.getSchool });
  const dashboard = useQuery({
    queryKey: ["analytics", "dashboard", "home"],
    queryFn: () => analyticsService.dashboard(),
    retry: false,
  });
  const health = useQuery({
    queryKey: ["core", "health"],
    queryFn: () => api.get<Health>("/health/"),
    retry: false,
    refetchInterval: 60_000,
  });

  const quickLinks = useQuickLinks();
  const kpis = dashboard.data?.kpis ?? [];
  const term = context.data?.academic_term;
  const year = context.data?.academic_year;

  // Group KPIs into module cards, in a stable order.
  const groups = new Map<string, { area: ModuleArea; kpis: Kpi[] }>();
  for (const kpi of kpis) {
    const area = areaFor(kpi);
    if (!groups.has(area.key)) groups.set(area.key, { area, kpis: [] });
    groups.get(area.key)!.kpis.push(kpi);
  }
  const cards = [...groups.values()].sort(
    (a, b) => (AREA_ORDER.indexOf(a.area.key) + 1 || 99) - (AREA_ORDER.indexOf(b.area.key) + 1 || 99)
  );

  const withValue = kpis.filter((k) => k.value !== null).length;
  const coverage = kpis.length ? Math.round((withValue / kpis.length) * 100) : 0;
  const modulesReporting = cards.filter((c) => c.kpis.some((k) => k.value !== null)).length;
  const checks = Object.entries(health.data?.checks ?? {});
  const servicesOk = checks.filter(([, v]) => v === "ok").length;
  const attention = kpis.filter((k) => k.value === null || (k.key === "incidents" && Number(k.value) > 0)).length;

  const updatedAt = Math.max(dashboard.dataUpdatedAt, health.dataUpdatedAt);
  const refreshing = dashboard.isFetching || health.isFetching;
  const refresh = () => {
    void dashboard.refetch();
    void health.refetch();
  };

  return (
    <>
      {/* ------------------------------------------------ header */}
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">Executive overview</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">School pulse</h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Welcome back, {user?.first_name || user?.username}. Live figures from across {school.data?.name || "the school"}, grouped so you can act on them.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="hidden text-xs text-muted-foreground sm:inline">
            {updatedAt ? `Updated ${new Date(updatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "Loading…"}
          </span>
          <button
            type="button"
            onClick={refresh}
            disabled={refreshing}
            aria-label="Refresh figures"
            className="grid size-9 place-items-center rounded-xl border bg-card text-muted-foreground shadow-sm transition-colors hover:text-foreground disabled:opacity-60"
          >
            <RefreshCw className={cn("size-4", refreshing && "animate-spin")} aria-hidden />
          </button>
        </div>
      </div>

      {/* ------------------------------------------------ hero */}
      <section className="relative mb-8 overflow-hidden rounded-2xl bg-[#0b2344] px-6 py-7 text-white shadow-lg sm:px-8 sm:py-8">
        <div aria-hidden className="pointer-events-none absolute -right-16 -top-28 size-72 rounded-full bg-sky-400/[0.07] blur-2xl" />
        <div className="relative">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-sky-200">Live command view</p>
              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1.5">
                  <CalendarDays className="size-3.5 text-sky-300" aria-hidden />
                  {year?.name ?? "Academic year not set"}
                </span>
                <span className="rounded-full border border-white/15 bg-white/10 px-3 py-1.5">{term?.name ?? "Current term not set"}</span>
              </div>
            </div>
            <Globe className="-mr-2 -mt-3 size-24 shrink-0 drop-shadow-[0_10px_24px_rgba(0,0,0,0.35)] sm:-mr-1 sm:-mt-4 sm:size-32" />
          </div>

          <div className="mt-6 grid gap-3 sm:grid-cols-3">
            <HeroFigure
              value={health.isLoading ? "…" : health.isError ? "—" : `${servicesOk}/${checks.length}`}
              label="Services healthy"
              detail={
                health.isError
                  ? "Health check unreachable"
                  : checks.map(([k, v]) => `${SERVICE_LABEL[k] ?? k}: ${v}`).join(" · ")
              }
              dot={health.isError ? "bg-rose-400" : servicesOk === checks.length ? "bg-emerald-400" : "bg-amber-400"}
            />
            <HeroFigure value={dashboard.isLoading ? "…" : String(modulesReporting)} label="Modules reporting" detail={`${cards.length} visible to your role`} />
            <HeroFigure value={dashboard.isLoading ? "…" : String(attention)} label="Signals to review" detail="Missing figures and open incidents" />
          </div>

          <div className="mt-6">
            <div className="mb-2 flex items-center justify-between text-xs text-slate-300">
              <span>Data coverage</span>
              <span className="font-semibold text-white">{dashboard.isLoading ? "…" : `${coverage}%`}</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-white/10">
              <div
                className="h-full rounded-full bg-gradient-to-r from-emerald-400 via-sky-400 to-amber-300 transition-[width] duration-700"
                style={{ width: `${dashboard.isLoading ? 0 : coverage}%` }}
              />
            </div>
          </div>

          {can("reporting.bi") ? (
            <Link href="/analytics" className="mt-6 inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-semibold text-[#0b2344] transition-colors hover:bg-sky-50">
              Explore analytics <ArrowRight className="size-4" aria-hidden />
            </Link>
          ) : null}
        </div>
      </section>

      {/* ------------------------------------------------ charts */}
      {can("reporting.bi") ? <DashboardCharts /> : null}

      {/* ------------------------------------------------ module cards */}
      <div className="mb-4">
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">By module</p>
        <h2 className="mt-1 text-xl font-semibold tracking-tight">Where things stand</h2>
        {dashboard.data ? (
          <p className="mt-1 text-sm text-muted-foreground">
            {dashboard.data.date_from} to {dashboard.data.date_to} · {dashboard.data.academic_year}
          </p>
        ) : null}
      </div>

      {dashboard.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Card key={i}>
              <CardContent className="space-y-4 pt-5">
                <Skeleton className="h-9 w-40" />
                <div className="grid grid-cols-2 gap-3">
                  <Skeleton className="h-16" />
                  <Skeleton className="h-16" />
                </div>
                <Skeleton className="h-3 w-full" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : dashboard.isError ? (
        <ErrorState message="Could not load headline figures." onRetry={() => dashboard.refetch()} />
      ) : cards.length > 0 ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {cards.map(({ area, kpis: items }) => (
            <ModuleCard key={area.key} area={area} kpis={items} canOpen={!area.linkModule || can(area.linkModule, "view")} />
          ))}
        </div>
      ) : (
        <Card>
          <CardContent className="pt-6 text-sm text-muted-foreground">
            No headline figures are visible to your role. Use the shortcuts below to get to work.
          </CardContent>
        </Card>
      )}

      {/* ------------------------------------------------ quick links */}
      {quickLinks.length > 0 ? (
        <div className="mt-10">
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">Your workspace</p>
          <h2 className="mb-4 mt-1 text-xl font-semibold tracking-tight">Jump back in</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {quickLinks.map((link) => {
              const Icon = LINK_ICON[link.href] ?? ArrowRight;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  className="group flex items-center gap-3 rounded-xl border border-border bg-card px-4 py-3 text-sm shadow-sm transition-colors hover:border-primary/40 hover:bg-accent/40"
                >
                  <span className="grid size-9 place-items-center rounded-lg bg-primary/10 text-primary">
                    <Icon className="size-4" aria-hidden />
                  </span>
                  <span className="flex-1">
                    <span className="block font-medium">{link.label}</span>
                    <span className="block text-xs text-muted-foreground">{link.section}</span>
                  </span>
                  <ArrowRight className="size-4 text-muted-foreground/50 transition-transform group-hover:translate-x-0.5 group-hover:text-primary" aria-hidden />
                </Link>
              );
            })}
          </div>
        </div>
      ) : null}
    </>
  );
}

// ------------------------------------------------------------------ pieces

function HeroFigure({ value, label, detail, dot }: { value: string; label: string; detail?: string; dot?: string }) {
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.06] p-4">
      <p className="flex items-center gap-2 text-3xl font-semibold tabular-nums">
        {value}
        {dot ? <span className={cn("size-2 rounded-full", dot)} aria-hidden /> : null}
      </p>
      <p className="mt-1 text-sm text-slate-200">{label}</p>
      {detail ? <p className="mt-1 truncate text-xs text-slate-400" title={detail}>{detail}</p> : null}
    </div>
  );
}

function ModuleCard({ area, kpis, canOpen }: { area: ModuleArea; kpis: Kpi[]; canOpen: boolean }) {
  const Icon = area.icon;
  const figures = kpis.filter((k) => k.unit !== "percent");
  const rates = kpis.filter((k) => k.unit === "percent");
  const shown = figures.length ? figures : rates;

  return (
    <Card className="flex h-full flex-col border-border/80 shadow-sm transition-shadow hover:shadow-md">
      <CardContent className="flex flex-1 flex-col gap-4 pt-5">
        <div className="flex items-center gap-3">
          <span className={cn("grid size-10 place-items-center rounded-xl", area.accent)}>
            <Icon className="size-5" aria-hidden />
          </span>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{area.eyebrow}</p>
            <h3 className="font-semibold leading-tight">{area.label}</h3>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          {shown.slice(0, 4).map((kpi) => (
            <div key={kpi.key} className="rounded-xl bg-muted/50 p-3" title={kpi.note}>
              <p className="text-xl font-semibold tabular-nums">{formatKpi(kpi)}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">{kpi.label}</p>
              {kpi.unavailable ? <p className="mt-1 text-[11px] text-warning-foreground">{kpi.unavailable}</p> : null}
            </div>
          ))}
        </div>

        {figures.length && rates.length ? (
          <div className="space-y-2.5">
            {rates.map((kpi) => {
              const pct = percentOf(kpi);
              return (
                <div key={kpi.key}>
                  <div className="mb-1 flex justify-between text-xs">
                    <span className="text-muted-foreground">{kpi.label}</span>
                    <span className="font-medium tabular-nums">{formatKpi(kpi)}</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                    <div className={cn("h-full rounded-full transition-[width] duration-700", area.bar)} style={{ width: `${pct ?? 0}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        ) : null}

        <div className="mt-auto border-t pt-3">
          {canOpen ? (
            <Link href={area.href} className="flex items-center justify-between text-sm font-medium text-primary hover:underline">
              Open {area.label.toLowerCase()}
              <ArrowUpRight className="size-4" aria-hidden />
            </Link>
          ) : (
            <p className="text-xs text-muted-foreground">Figures only — no access to the module itself.</p>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
