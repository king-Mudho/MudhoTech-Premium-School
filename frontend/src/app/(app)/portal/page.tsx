"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import type { LucideIcon } from "lucide-react";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  CalendarCheck,
  CalendarDays,
  ClipboardList,
  Download,
  GraduationCap,
  HeartPulse,
  Library,
  ShieldCheck,
  Trophy,
  Users,
  Wallet,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ErrorState } from "@/components/shared/states";
import { NAVIGATION } from "@/lib/navigation";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { api, API_BASE_URL } from "@/services/client";
import { settingsService } from "@/services/settings";
import { SubmitHomework } from "@/features/homework/submit-homework";
import { OwnSubmission, type OwnSubmissionData } from "@/features/homework/own-submission";

type Homework = { id: number; has_attachment: boolean; submitted: boolean; own_submission?: OwnSubmissionData | null; title: string; subject: string; instructions: string; due_on: string; status: string | null };
type Learner = { id: number; name: string; admission_no: string; class_name: string | null; year: string | null; homework: Homework[]; attendance: { date: string; status: string }[]; results: { exam: string; subject: string; mark: string | null; full_marks: string; was_present: boolean }[] };
type PersonalData = { learners: Learner[] };

const PORTALS: Record<string, { title: string; description: string; icon: LucideIcon; paths: string[] }> = {
  super_admin: { title: "School leadership", icon: ShieldCheck, description: "Manage the school workspace, people and operational oversight.", paths: ["/dashboard", "/analytics", "/admin/users", "/admin/roles", "/settings/school", "/reports"] },
  admin: { title: "Administration", icon: ShieldCheck, description: "Manage school operations, records, settings and communications.", paths: ["/dashboard", "/learners", "/admin/users", "/settings/academic", "/certificates/issue", "/reports"] },
  teacher: { title: "Teacher", icon: BookOpen, description: "Organise your teaching, class work and learner progress.", paths: ["/attendance/learners", "/homework", "/examinations/exams", "/academics/timetable", "/downloads/manage", "/messages/board"] },
  librarian: { title: "Library", icon: Library, description: "Manage the catalogue, lending and library members.", paths: ["/library/catalogue", "/library/loans", "/library/members", "/learners", "/messages/inbox"] },
  accountant: { title: "Finance", icon: Wallet, description: "Review school finances, fees, transactions and reports.", paths: ["/billing/invoices", "/billing/statements", "/finance/journal", "/finance/trial-balance", "/finance/bank-reconciliation", "/reports"] },
  cashier: { title: "Cashier", icon: Wallet, description: "Find invoices, record payments and review receipts.", paths: ["/billing/invoices", "/billing/receipts", "/billing/statements", "/uniforms/pos", "/finance/cash-book", "/helpdesk/desk"] },
  hr_officer: { title: "Human resources", icon: Users, description: "Work with staff records, attendance, leave and payroll.", paths: ["/staff", "/attendance/staff", "/payroll/leave", "/payroll/runs", "/messages/inbox"] },
  school_nurse: { title: "School health", icon: HeartPulse, description: "Access authorised medical alerts and health records.", paths: ["/medical/alerts", "/medical/records", "/medical/access-log", "/learners", "/messages/inbox"] },
  learner: { title: "Student", icon: GraduationCap, description: "Your homework, attendance, results and school messages in one place.", paths: ["/downloads", "/messages/board", "/messages/inbox"] },
  guardian: { title: "Parent and guardian", icon: Users, description: "Follow homework, attendance and results for your linked children.", paths: ["/downloads", "/messages/board", "/messages/inbox"] },
  other: { title: "My workspace", icon: ShieldCheck, description: "Open the areas available to your account.", paths: ["/dashboard", "/messages/inbox", "/downloads"] },
};

// ------------------------------------------------------------------ helpers

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
}

function daysUntil(iso: string) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const due = new Date(`${iso}T00:00:00`);
  return Math.round((due.getTime() - today.getTime()) / 86_400_000);
}

function dueBadge(h: Homework): { text: string; cls: string } {
  if (h.submitted) return { text: "Submitted", cls: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400" };
  const d = daysUntil(h.due_on);
  if (d < 0) return { text: `Overdue · ${h.due_on}`, cls: "bg-rose-500/10 text-rose-700 dark:text-rose-400" };
  if (d === 0) return { text: "Due today", cls: "bg-amber-500/15 text-amber-700 dark:text-amber-400" };
  if (d <= 3) return { text: `Due in ${d} day${d === 1 ? "" : "s"}`, cls: "bg-amber-500/15 text-amber-700 dark:text-amber-400" };
  return { text: `Due ${h.due_on}`, cls: "bg-muted text-muted-foreground" };
}

/** Attendance types are school-configured, so colour by name. */
function attendanceTone(status: string) {
  const s = status.toLowerCase();
  if (s.includes("absent")) return "bg-rose-500/10 text-rose-700 dark:text-rose-400";
  if (s.includes("late") || s.includes("half")) return "bg-amber-500/15 text-amber-700 dark:text-amber-400";
  if (s.includes("present")) return "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400";
  return "bg-muted text-muted-foreground";
}

function summarise(learner: Learner) {
  const marked = learner.attendance.filter((a) => !a.status.toLowerCase().includes("holiday"));
  const present = marked.filter((a) => !a.status.toLowerCase().includes("absent")).length;
  const pending = learner.homework.filter((h) => !h.submitted && daysUntil(h.due_on) >= 0).length;
  const scored = learner.results.filter((r) => r.was_present && r.mark !== null && Number(r.full_marks) > 0);
  const avg = scored.length ? Math.round(scored.reduce((sum, r) => sum + (Number(r.mark) / Number(r.full_marks)) * 100, 0) / scored.length) : null;
  return { marked: marked.length, present, pending, avg, scoredCount: scored.length };
}

// ------------------------------------------------------------------ personal (learner / guardian)

function SummaryTile({ icon: Icon, value, label, tone }: { icon: LucideIcon; value: string; label: string; tone: string }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border bg-card p-3">
      <span className={cn("grid size-9 shrink-0 place-items-center rounded-lg", tone)}><Icon className="size-4" aria-hidden /></span>
      <span className="min-w-0">
        <span className="block text-lg font-semibold tabular-nums leading-tight">{value}</span>
        <span className="block truncate text-xs text-muted-foreground">{label}</span>
      </span>
    </div>
  );
}

function Column({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold"><Icon className="size-4 text-primary" aria-hidden />{title}</h3>
      {children}
    </div>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="rounded-lg border border-dashed p-4 text-center text-sm text-muted-foreground">{children}</p>;
}

function LearnerCard({ learner, isLearner }: { learner: Learner; isLearner: boolean }) {
  const s = summarise(learner);
  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center gap-4 border-b bg-muted/30 px-5 py-4">
        <span className="grid size-12 place-items-center rounded-full bg-primary text-base font-semibold text-primary-foreground">{initials(learner.name)}</span>
        <div className="min-w-0 flex-1">
          <h3 className="text-lg font-semibold leading-tight">{learner.name}</h3>
          <p className="text-sm text-muted-foreground">
            {learner.admission_no} · {learner.class_name ? `${learner.class_name} · ${learner.year}` : "No active enrolment in the current academic year"}
          </p>
        </div>
        <Link className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline" href={`/portal/learners/${learner.id}`}>
          Full details <ArrowUpRight className="size-4" aria-hidden />
        </Link>
      </div>

      <CardContent className="space-y-6 pt-5">
        <div className="grid gap-3 sm:grid-cols-3">
          <SummaryTile icon={CalendarCheck} tone="bg-emerald-500/10 text-emerald-600" value={s.marked ? `${s.present}/${s.marked}` : "—"} label="Days present (recent)" />
          <SummaryTile icon={ClipboardList} tone="bg-amber-500/15 text-amber-600" value={String(s.pending)} label="Homework still to hand in" />
          <SummaryTile icon={Trophy} tone="bg-indigo-500/10 text-indigo-600" value={s.avg === null ? "—" : `${s.avg}%`} label={s.scoredCount ? `Average of ${s.scoredCount} released results` : "No released results yet"} />
        </div>

        <div className="grid gap-6 lg:grid-cols-3">
          <Column icon={BookOpen} title="Homework">
            {learner.homework.length ? (
              <ul className="space-y-3 text-sm">
                {learner.homework.map((h) => {
                  const badge = dueBadge(h);
                  return (
                    <li key={h.id} className="rounded-xl border bg-card p-3">
                      <div className="flex items-start justify-between gap-2">
                        <span className="min-w-0">
                          <strong className="block">{h.title}</strong>
                          <span className="text-xs text-muted-foreground">{h.subject}</span>
                        </span>
                        <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium", badge.cls)}>{badge.text}</span>
                      </div>
                      {h.instructions ? <p className="mt-2 line-clamp-4 whitespace-pre-wrap text-muted-foreground">{h.instructions}</p> : null}
                      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                        {h.has_attachment ? (
                          <a className="inline-flex items-center gap-1 font-medium text-primary hover:underline" href={`${API_BASE_URL}/personal-portal/homework/${h.id}/attachment/`}>
                            <Download className="size-3.5" aria-hidden /> Attachment
                          </a>
                        ) : null}
                        <span className="text-muted-foreground">{h.status ?? "Not yet evaluated"}</span>
                      </div>
                      {!h.submitted && isLearner ? <div className="mt-2"><SubmitHomework id={h.id} /></div> : null}
                      {h.own_submission ? <OwnSubmission submission={h.own_submission} /> : null}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <Empty>No homework for the current enrolment.</Empty>
            )}
          </Column>

          <Column icon={CalendarDays} title="Attendance">
            {learner.attendance.length ? (
              <ul className="divide-y rounded-xl border text-sm">
                {learner.attendance.map((a) => (
                  <li key={a.date} className="flex items-center justify-between gap-2 px-3 py-2">
                    <span className="tabular-nums">{new Date(`${a.date}T00:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })}</span>
                    <span className={cn("rounded-full px-2 py-0.5 text-xs font-medium", attendanceTone(a.status))}>{a.status}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>No attendance marks yet.</Empty>
            )}
          </Column>

          <Column icon={GraduationCap} title="Released results">
            {learner.results.length ? (
              <ul className="space-y-2 text-sm">
                {learner.results.map((r, i) => {
                  const pct = r.was_present && r.mark !== null && Number(r.full_marks) > 0 ? Math.max(0, Math.min(100, (Number(r.mark) / Number(r.full_marks)) * 100)) : null;
                  return (
                    <li key={`${r.exam}-${r.subject}-${i}`} className="rounded-xl border p-3">
                      <div className="flex items-baseline justify-between gap-2">
                        <strong className="truncate">{r.subject}</strong>
                        <span className="shrink-0 tabular-nums">{r.was_present ? `${r.mark ?? "—"} / ${r.full_marks}` : <span className="text-rose-600">Absent</span>}</span>
                      </div>
                      <p className="text-xs text-muted-foreground">{r.exam}</p>
                      {pct !== null ? (
                        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-muted">
                          <div className="h-full rounded-full bg-indigo-500" style={{ width: `${pct}%` }} />
                        </div>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <Empty>No released results yet.</Empty>
            )}
          </Column>
        </div>
        <p className="text-xs text-muted-foreground">Showing up to 10 recent items in each section. Open full details for the complete history.</p>
      </CardContent>
    </Card>
  );
}

function PersonalOverview() {
  const { user } = useAuth();
  const personal = useQuery({ queryKey: ["personal-portal"], queryFn: () => api.get<PersonalData>("/personal-portal/") });
  if (personal.isLoading) {
    return (
      <Card><CardContent className="space-y-4 pt-5"><Skeleton className="h-12 w-64" /><div className="grid gap-3 sm:grid-cols-3"><Skeleton className="h-16" /><Skeleton className="h-16" /><Skeleton className="h-16" /></div><Skeleton className="h-40" /></CardContent></Card>
    );
  }
  if (personal.isError) return <ErrorState message="Your school information could not be loaded." onRetry={() => { void personal.refetch(); }} />;
  if (!personal.data?.learners.length) return <Card><CardContent className="pt-6 text-sm text-muted-foreground">No active learner is linked to this account. Ask the school administrator to check the account link.</CardContent></Card>;
  return <div className="space-y-6">{personal.data.learners.map((learner) => <LearnerCard key={learner.id} learner={learner} isLearner={user?.user_type === "learner"} />)}</div>;
}

// ------------------------------------------------------------------ page

export default function PortalPage() {
  const { user, can, canAnyInGroup } = useAuth();
  const [selected, setSelected] = useState("");
  const context = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext, staleTime: 5 * 60_000, enabled: !!user });
  if (!user) return null;

  const personal = user.user_type === "learner" || user.user_type === "guardian";
  const roles = personal ? [user.user_type] : [...new Set([...(user.is_superuser ? ["super_admin"] : []), ...user.roles.map((r) => r.code)])];
  const choices = roles.filter((role) => PORTALS[role]);
  const role = choices.includes(selected) ? selected : choices[0] ?? "other";
  const portal = PORTALS[role];
  const Icon = portal.icon;

  const all = NAVIGATION.flatMap((section) => section.items.map((item) => ({ ...item, section: section.label, group: section.group, icon: section.icon })));
  const links = portal.paths
    .map((path) => all.find((item) => item.href === path))
    .filter((item): item is NonNullable<typeof item> => !!item && (!item.module || can(item.module, item.action ?? "view")) && (!item.group || canAnyInGroup(item.group)));

  const year = context.data?.academic_year?.name;
  const term = context.data?.academic_term?.name;

  return (
    <div className="space-y-8">
      <section className="relative overflow-hidden rounded-2xl bg-[#0b2344] p-6 text-white shadow-lg sm:p-8">
        <div aria-hidden className="pointer-events-none absolute -right-16 -top-28 size-72 rounded-full border-[48px] border-white/[0.04]" />
        <div className="relative flex flex-wrap items-start gap-5">
          <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-white/10 text-sky-300"><Icon className="size-7" aria-hidden /></span>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-sky-200">{context.data?.school_name || "School portal"}</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">{portal.title} portal</h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-300">Welcome, {user.first_name || user.username}. {portal.description}</p>
            <div className="mt-4 flex flex-wrap gap-2 text-xs">
              <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1.5"><CalendarDays className="size-3.5 text-sky-300" aria-hidden />{year ?? "Academic year not set"}</span>
              {term ? <span className="rounded-full border border-white/15 bg-white/10 px-3 py-1.5">{term}</span> : null}
            </div>
          </div>
        </div>
        {choices.length > 1 ? (
          <div className="relative mt-6 border-t border-white/10 pt-4">
            <p className="mb-2 text-xs text-slate-300">You hold more than one role. Switch portal:</p>
            <div role="tablist" aria-label="Switch portal" className="flex flex-wrap gap-2">
              {choices.map((code) => (
                <button
                  key={code}
                  type="button"
                  role="tab"
                  aria-selected={code === role}
                  onClick={() => setSelected(code)}
                  className={cn(
                    "rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors",
                    code === role ? "bg-white text-[#0b2344]" : "border border-white/20 bg-white/5 text-white hover:bg-white/15"
                  )}
                >
                  {PORTALS[code].title}
                </button>
              ))}
            </div>
          </div>
        ) : null}
      </section>

      {personal ? (
        <section>
          <p className="text-xs font-semibold uppercase tracking-wider text-primary">{role === "guardian" ? "Your children" : "My learning"}</p>
          <h2 className="mb-4 mt-1 text-xl font-semibold tracking-tight">{role === "guardian" ? "Your linked learners" : "My school information"}</h2>
          <PersonalOverview />
        </section>
      ) : null}

      <section>
        <p className="text-xs font-semibold uppercase tracking-wider text-primary">Your tools</p>
        <h2 className="mt-1 text-xl font-semibold tracking-tight">{personal ? "More for you" : "Where you'll work today"}</h2>
        <p className="mb-4 mt-1 text-sm text-muted-foreground">Available to your account based on its permissions.</p>
        {links.length ? (
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {links.map((link) => {
              const LinkIcon = link.icon;
              return (
                <Link key={link.href} href={link.href} className="group flex items-center gap-3 rounded-xl border bg-card p-4 shadow-sm transition-colors hover:border-primary/40 hover:bg-accent/40">
                  <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"><LinkIcon className="size-5" aria-hidden /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{link.label}</span>
                    <span className="block text-xs text-muted-foreground">{link.section}</span>
                  </span>
                  <ArrowRight className="size-4 text-muted-foreground/50 transition-transform group-hover:translate-x-0.5 group-hover:text-primary" aria-hidden />
                </Link>
              );
            })}
          </div>
        ) : (
          <Empty>No tools are assigned to this account. Contact your school administrator.</Empty>
        )}
        {!personal ? <p className="mt-4 text-sm text-muted-foreground">Everything else your account can open is in the menu, or press <kbd className="rounded border bg-muted px-1.5 text-xs">Ctrl K</kbd> to search.</p> : null}
      </section>
    </div>
  );
}
