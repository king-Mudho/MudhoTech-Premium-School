"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowRight,
  Banknote,
  CalendarDays,
  ClipboardCheck,
  FileBadge,
  Gavel,
  GraduationCap,
  ReceiptText,
  TrendingUp,
  Users,
  Wallet,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { StatCard, StatGrid, type StatTone } from "@/components/shared/stat-card";
import { ErrorState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { NAVIGATION } from "@/lib/navigation";
import { useAuth } from "@/providers/auth-provider";
import { analyticsService } from "@/services/analytics";
import { settingsService } from "@/services/settings";
import type { Kpi } from "@/types/analytics";

const KPI_META: Record<string, { icon: LucideIcon; tone: StatTone }> = {
  enrolled: { icon: GraduationCap, tone: "primary" },
  learners_on_roll: { icon: Users, tone: "default" },
  attendance_rate: { icon: ClipboardCheck, tone: "success" },
  absences: { icon: ClipboardCheck, tone: "warning" },
  invoiced: { icon: ReceiptText, tone: "default" },
  collected: { icon: Wallet, tone: "success" },
  collection_rate: { icon: TrendingUp, tone: "primary" },
  outstanding: { icon: Banknote, tone: "warning" },
  results_recorded: { icon: FileBadge, tone: "default" },
  average_score: { icon: TrendingUp, tone: "primary" },
  incidents: { icon: Gavel, tone: "destructive" },
};

function formatKpi(kpi: Kpi): string {
  if (kpi.value === null) return "—";
  const n = Number(kpi.value);
  if (kpi.unit === "percent") return `${n.toFixed(1)}%`;
  if (kpi.unit === "money")
    return `$${n.toLocaleString(undefined, {
      minimumFractionDigits: 0,
      maximumFractionDigits: 0,
    })}`;
  return n.toLocaleString();
}

/** A handful of first-level destinations the user can actually open. */
function useQuickLinks() {
  const { can, canAnyInGroup } = useAuth();
  const wanted = [
    "/learners",
    "/attendance/learners",
    "/billing/invoices",
    "/examinations/exams",
    "/finance/trial-balance",
    "/messages/inbox",
    "/staff",
    "/reports",
  ];
  const flat = NAVIGATION.flatMap((s) =>
    s.items.map((i) => ({ ...i, group: s.group, section: s.label }))
  );
  return wanted
    .map((href) => flat.find((i) => i.href === href))
    .filter(
      (i): i is NonNullable<typeof i> =>
        !!i &&
        (!i.module || can(i.module, i.action ?? "view")) &&
        (!i.group || canAnyInGroup(i.group))
    )
    .slice(0, 6);
}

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

export default function DashboardPage() {
  const { user } = useAuth();

  const context = useQuery({
    queryKey: ["settings", "current-context"],
    queryFn: settingsService.currentContext,
  });
  const school = useQuery({
    queryKey: ["settings", "school"],
    queryFn: settingsService.getSchool,
  });
  const dashboard = useQuery({
    queryKey: ["analytics", "dashboard", "home"],
    queryFn: () => analyticsService.dashboard(),
    retry: false,
  });

  const quickLinks = useQuickLinks();
  const kpis = dashboard.data?.kpis ?? [];
  const term = context.data?.academic_term;
  const year = context.data?.academic_year;

  return (
    <>
      <PageHeader
        title={`Welcome back, ${user?.first_name || user?.username}`}
        description={
          school.data?.name
            ? `${school.data.name} · ${year?.name ?? "no academic year set"}`
            : "Your school at a glance."
        }
      />

      {/* Context strip */}
      <Card className="mb-6" size="sm">
        <CardContent className="flex flex-wrap items-center gap-x-8 gap-y-3 pt-4 text-sm">
          <div className="flex items-center gap-2">
            <CalendarDays className="size-4 text-primary" aria-hidden />
            <span className="text-muted-foreground">Academic year</span>
            <span className="font-medium">{year?.name ?? "—"}</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-muted-foreground">Current term</span>
            {term ? (
              <span className="font-medium">
                {term.name}{" "}
                <span className="tabular-figures text-muted-foreground">
                  ({term.start_date} → {term.end_date})
                </span>
              </span>
            ) : (
              <span className="text-muted-foreground">not set</span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className="text-muted-foreground">Your roles</span>
            <span className="flex flex-wrap gap-1">
              {user?.roles.length ? (
                user.roles.map((r) => (
                  <Badge key={r.id} variant="secondary" className="font-normal">
                    {r.name}
                  </Badge>
                ))
              ) : (
                <span className="text-muted-foreground">none</span>
              )}
            </span>
          </div>
        </CardContent>
      </Card>

      {/* KPIs */}
      {dashboard.isLoading ? (
        <StatGrid>
          {Array.from({ length: 8 }).map((_, i) => (
            <Card key={i} className="h-full">
              <CardContent className="space-y-3 pt-5">
                <Skeleton className="h-4 w-28" />
                <Skeleton className="h-8 w-20" />
                <Skeleton className="h-3 w-32" />
              </CardContent>
            </Card>
          ))}
        </StatGrid>
      ) : dashboard.isError ? (
        <ErrorState
          message="Could not load headline figures."
          onRetry={() => dashboard.refetch()}
        />
      ) : kpis.length > 0 ? (
        <StatGrid>
          {kpis.map((kpi) => {
            const meta = KPI_META[kpi.key] ?? { icon: TrendingUp, tone: "default" as StatTone };
            return (
              <StatCard
                key={kpi.key}
                label={kpi.label}
                value={formatKpi(kpi)}
                sub={kpi.unavailable || undefined}
                hint={`${kpi.note}  ·  from ${kpi.module}`}
                icon={meta.icon}
                tone={meta.tone}
              />
            );
          })}
        </StatGrid>
      ) : (
        <Card>
          <CardContent className="pt-6 text-sm text-muted-foreground">
            No headline figures are visible to your role. Use the shortcuts below
            to get to work.
          </CardContent>
        </Card>
      )}

      {/* Quick links */}
      {quickLinks.length > 0 ? (
        <div className="mt-8">
          <h2 className="mb-3 text-sm font-semibold text-muted-foreground">
            Jump back in
          </h2>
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
                    <span className="block text-xs text-muted-foreground">
                      {link.section}
                    </span>
                  </span>
                  <ArrowRight
                    className="size-4 text-muted-foreground/50 transition-transform group-hover:translate-x-0.5 group-hover:text-primary"
                    aria-hidden
                  />
                </Link>
              );
            })}
          </div>
        </div>
      ) : null}
    </>
  );
}
