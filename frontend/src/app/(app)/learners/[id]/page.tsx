"use client";

/**
 * Learner profile.
 *
 * A header with who the learner is and the actions staff reach for most, four
 * figures that answer "how is this child doing?" (attendance, fees, results,
 * homework), then tabs. Each figure is fetched only when the user may see that
 * module, and a figure the API cannot give shows a dash rather than failing
 * the page.
 */

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Mail, Pencil, Receipt } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type ReactNode } from "react";
import { toast } from "sonner";

import { EmptyState, ErrorState, LoadingState } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AdmissionApplications } from "@/features/learners/admission-applications";
import { EditLearnerDetails } from "@/features/learners/edit-learner-details";
import { EnrolLearnerDialog } from "@/features/learners/enrol-learner-dialog";
import { LinkGuardianDialog } from "@/features/learners/link-guardian-dialog";
import { ProvisionPortalLogin } from "@/features/learners/provision-portal-login";
import { formatDecimal } from "@/lib/format-decimal.mjs";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { attendanceService } from "@/services/attendance";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";
import { examinationsService } from "@/services/examinations";
import { homeworkService } from "@/services/homework";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";
import type { Enrolment, LearnerDetail } from "@/types/learners";

type Tab = "overview" | "details" | "guardians" | "enrolment" | "applications";

const TABS: { key: Tab; label: string }[] = [
  { key: "overview", label: "Overview" },
  { key: "details", label: "Personal details" },
  { key: "guardians", label: "Guardians" },
  { key: "enrolment", label: "Enrolment" },
  { key: "applications", label: "Applications" },
];

/* ---------------------------------------------------------------- helpers */

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const todayIso = () => iso(new Date());

function fmtDate(value: string | null | undefined) {
  if (!value) return "—";
  const d = new Date(`${value}T00:00:00`);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function ageOf(dob: string | null) {
  if (!dob) return null;
  const birth = new Date(`${dob}T00:00:00`);
  const now = new Date();
  let age = now.getFullYear() - birth.getFullYear();
  if (now < new Date(now.getFullYear(), birth.getMonth(), birth.getDate())) age -= 1;
  return age >= 0 ? age : null;
}

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
}

/** Monday–Friday of the current week. */
function schoolWeek() {
  const now = new Date();
  const monday = new Date(now);
  monday.setDate(now.getDate() - ((now.getDay() + 6) % 7));
  return Array.from({ length: 5 }, (_, i) => {
    const d = new Date(monday);
    d.setDate(monday.getDate() + i);
    return { date: iso(d), label: d.toLocaleDateString("en-GB", { weekday: "short" }) };
  });
}

/** The enrolment that matters now: active in the current year, else the latest. */
function currentEnrolment(enrolments: Enrolment[], yearId?: number) {
  return (
    enrolments.find((e) => e.is_active && e.academic_year === yearId) ??
    [...enrolments].sort((a, b) => b.enrolled_on.localeCompare(a.enrolled_on))[0]
  );
}

const STATUS_TONE: Record<string, string> = {
  present: "bg-emerald-50 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300",
  absent: "bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300",
  late: "bg-amber-50 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300",
  late_excused: "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/40 dark:text-indigo-300",
  half_day: "bg-sky-50 text-sky-800 dark:bg-sky-950/40 dark:text-sky-300",
  holiday: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
};

/* ---------------------------------------------------------------- page */

export default function LearnerDetailPage() {
  const params = useParams<{ id: string }>();
  const id = Number(params.id);
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const [tab, setTab] = useState<Tab>("overview");

  const learner = useQuery({
    queryKey: ["learners", "detail", id],
    queryFn: () => learnersService.get(id),
    enabled: Number.isFinite(id),
  });

  const context = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext });

  const setActive = useMutation({
    mutationFn: (is_active: boolean) => learnersService.setActive(id, is_active),
    onSuccess: (updated) => {
      toast.success(updated.is_active ? "Learner reinstated." : "Learner withdrawn.");
      queryClient.invalidateQueries({ queryKey: ["learners"] });
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not update."),
  });

  if (learner.isLoading) return <LoadingState label="Loading learner…" />;
  if (learner.isError || !learner.data) {
    return <ErrorState message="Could not load this learner." onRetry={() => learner.refetch()} />;
  }

  const data = learner.data;
  const enrolment = currentEnrolment(data.enrolments, context.data?.academic_year?.id);
  const age = ageOf(data.date_of_birth);
  const canChange = can("learners.learner", "change");

  return (
    <div className="space-y-5">
      <nav aria-label="Breadcrumb" className="text-sm text-muted-foreground">
        <Link href="/learners" className="hover:text-foreground hover:underline">
          Learners
        </Link>
        <span className="mx-2">/</span>
        <span className="text-foreground">{data.full_name}</span>
      </nav>

      {/* ------------------------------------------------ identity header */}
      <section className="flex flex-col gap-4 rounded-2xl border bg-card p-5 sm:flex-row sm:items-center">
        <span className="grid size-16 shrink-0 place-items-center rounded-full bg-primary/10 text-lg font-semibold text-primary sm:size-[72px]">
          {initials(data.full_name)}
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-semibold tracking-tight sm:text-[28px]">{data.full_name}</h1>
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs font-medium">
            <span className="rounded-full bg-muted px-2.5 py-1 tabular-nums text-muted-foreground">{data.admission_no}</span>
            {enrolment ? (
              <span className="rounded-full bg-primary/10 px-2.5 py-1 text-primary">
                {enrolment.class_section_label} · {enrolment.academic_year_name}
              </span>
            ) : (
              <span className="rounded-full bg-amber-50 px-2.5 py-1 text-amber-800 dark:bg-amber-950/40 dark:text-amber-300">Not enrolled</span>
            )}
            {data.is_active ? (
              <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">Active</span>
            ) : (
              <span className="rounded-full bg-rose-50 px-2.5 py-1 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">Withdrawn</span>
            )}
            <span className="rounded-full bg-muted px-2.5 py-1 text-muted-foreground first-letter:uppercase">
              {data.gender === "male" ? "Boy" : data.gender === "female" ? "Girl" : data.gender}
              {age !== null ? ` · ${age} yrs` : ""}
            </span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {canChange ? (
            <Button variant="outline" onClick={() => setTab("details")}>
              <Pencil className="size-4" aria-hidden /> Edit details
            </Button>
          ) : null}
          {can("billing.payment", "add") && data.is_active ? (
            <Button variant="outline" asChild>
              <Link href="/billing/receipts">
                <Receipt className="size-4" aria-hidden /> Record payment
              </Link>
            </Button>
          ) : null}
          {can("messaging.campaign", "add") && data.guardian_links.length > 0 ? (
            <Button asChild>
              <Link href="/messages/compose">
                <Mail className="size-4" aria-hidden /> Message guardian
              </Link>
            </Button>
          ) : null}
          {canChange ? (
            <Button
              variant={data.is_active ? "ghost" : "default"}
              className={data.is_active ? "text-destructive hover:text-destructive" : undefined}
              disabled={setActive.isPending}
              onClick={() => {
                const next = !data.is_active;
                if (!next && !window.confirm(`Withdraw ${data.full_name}? Their login will be disabled.`)) return;
                setActive.mutate(next);
              }}
            >
              {data.is_active ? "Withdraw" : "Reinstate"}
            </Button>
          ) : null}
        </div>
      </section>

      {!data.is_active ? (
        <div role="status" className="rounded-xl border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm">
          Withdrawn on {fmtDate(data.deactivated_on)}. The portal login is disabled.
        </div>
      ) : null}

      <StatTiles learner={data} enrolment={enrolment} />

      {/* ------------------------------------------------ tabs */}
      <div role="tablist" aria-label="Learner sections" className="flex gap-1 overflow-x-auto border-b">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            id={`tab-${t.key}`}
            aria-selected={tab === t.key}
            aria-controls={`panel-${t.key}`}
            onClick={() => setTab(t.key)}
            className={cn(
              "-mb-px shrink-0 border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors",
              tab === t.key ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground"
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === "overview" ? <Overview learner={data} enrolment={enrolment} onShowTab={setTab} /> : null}
        {tab === "details" ? <PersonalDetails learner={data} /> : null}
        {tab === "guardians" ? <Guardians learner={data} /> : null}
        {tab === "enrolment" ? <EnrolmentTab learner={data} /> : null}
        {tab === "applications" ? <AdmissionApplications learner={data} /> : null}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- shared bits */

function Panel({ title, action, children, className }: { title: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-2xl border bg-card p-5", className)}>
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

function Tile({ label, value, hint, loading }: { label: string; value: ReactNode; hint: ReactNode; loading?: boolean }) {
  return (
    <div className="rounded-2xl border bg-card p-4">
      <p className="text-sm text-muted-foreground">{label}</p>
      {loading ? (
        <div className="mt-2 h-8 w-20 animate-pulse rounded bg-muted" />
      ) : (
        <p className="mt-1 text-[28px] font-semibold leading-tight tabular-nums">{value}</p>
      )}
      <p className="mt-1 text-xs text-muted-foreground">{hint}</p>
    </div>
  );
}

/* ---------------------------------------------------------------- stat tiles */

function useLatestReportCard(enrolment?: Enrolment) {
  const { can } = useAuth();
  const allowed = Boolean(enrolment) && can("examinations.exam", "view") && can("examinations.report_card", "view");
  const exams = useQuery({
    queryKey: ["examinations", "exams", "published", enrolment?.academic_year],
    queryFn: () => examinationsService.listExams({ academic_year: enrolment!.academic_year, is_published: true, page_size: 50 }),
    enabled: allowed,
  });
  const latest = [...(exams.data?.results ?? [])].sort((a, b) => b.id - a.id)[0];
  const card = useQuery({
    queryKey: ["examinations", "report-card", enrolment?.id, latest?.id],
    queryFn: () => examinationsService.reportCard(enrolment!.id, latest!.id),
    enabled: allowed && Boolean(latest),
    retry: false,
  });
  return { allowed, loading: exams.isLoading || card.isLoading, card: card.data, hasExam: Boolean(latest) };
}

function StatTiles({ learner, enrolment }: { learner: LearnerDetail; enrolment?: Enrolment }) {
  const { can } = useAuth();
  const context = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext });
  const term = context.data?.academic_term;

  const canAttendance = Boolean(enrolment) && can("attendance.report", "view");
  const attendance = useQuery({
    queryKey: ["attendance", "summary", enrolment?.id, term?.start_date],
    queryFn: () => attendanceService.summary(enrolment!.id, term?.start_date, todayIso()),
    enabled: canAttendance && !context.isLoading,
    retry: false,
  });

  const canFees = can("billing.statement", "view");
  const statement = useQuery({
    queryKey: ["billing", "statement", learner.id],
    queryFn: () => billingService.statement(learner.id),
    enabled: canFees,
    retry: false,
  });

  const results = useLatestReportCard(enrolment);

  const canHomework = Boolean(enrolment) && can("homework.assignment", "view");
  const homework = useQuery({
    queryKey: ["homework", "open", enrolment?.class_section, enrolment?.academic_year],
    queryFn: () =>
      homeworkService.list({
        class_section: enrolment!.class_section,
        academic_year: enrolment!.academic_year,
        is_active: true,
        ordering: "due_on",
        page_size: 50,
      }),
    enabled: canHomework,
    retry: false,
  });
  const today = todayIso();
  const open = (homework.data?.results ?? []).filter((h) => h.due_on >= today);
  const next = open[0];

  const rate = attendance.data?.attendance_rate;
  const balance = statement.data?.balance;
  const owes = balance !== undefined && Number(balance) > 0;
  const pct = results.card?.overall_percentage;

  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <Tile
        label="Attendance this term"
        loading={canAttendance && attendance.isLoading}
        value={rate !== null && rate !== undefined ? `${Math.round(rate)}%` : "—"}
        hint={
          !canAttendance
            ? enrolment ? "No access" : "Not enrolled"
            : attendance.data
              ? `${attendance.data.days_present} of ${attendance.data.days_counted} school days`
              : "No register taken yet"
        }
      />
      <Tile
        label="Fee balance"
        loading={canFees && statement.isLoading}
        value={<span className={owes ? "text-rose-700 dark:text-rose-400" : undefined}>{balance !== undefined ? formatDecimal(balance) : "—"}</span>}
        hint={
          !canFees
            ? "No access"
            : statement.data
              ? owes
                ? `Owing across ${statement.data.invoices.filter((i) => Number(i.balance) > 0).length} invoice(s)`
                : statement.data.invoices.length
                  ? "Paid in full"
                  : "No invoices yet"
              : "Statement unavailable"
        }
      />
      <Tile
        label="Average result"
        loading={results.allowed && results.loading}
        value={pct ? `${Math.round(Number(pct))}%` : "—"}
        hint={
          !results.allowed
            ? enrolment ? "No access" : "Not enrolled"
            : results.card
              ? `${results.card.exam} · ${results.card.subjects_sat} subjects`
              : results.hasExam ? "No marks for this learner" : "No published exams"
        }
      />
      <Tile
        label="Homework"
        loading={canHomework && homework.isLoading}
        value={canHomework ? `${open.length} due` : "—"}
        hint={
          !canHomework
            ? enrolment ? "No access" : "Not enrolled"
            : next
              ? `Next: ${next.subject_name}, ${new Date(`${next.due_on}T00:00:00`).toLocaleDateString("en-GB", { weekday: "long" })}`
              : "Nothing set for this class"
        }
      />
    </div>
  );
}

/* ---------------------------------------------------------------- overview */

function Overview({ learner, enrolment, onShowTab }: { learner: LearnerDetail; enrolment?: Enrolment; onShowTab: (t: Tab) => void }) {
  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="min-w-0 space-y-5">
        <AttendanceWeek enrolment={enrolment} />
        <RecentResults enrolment={enrolment} />
      </div>
      <div className="space-y-5">
        <Panel
          title="Guardians"
          action={
            <button type="button" onClick={() => onShowTab("guardians")} className="text-sm font-medium text-primary hover:underline">
              Manage
            </button>
          }
        >
          {learner.guardian_links.length === 0 ? (
            <p className="text-sm text-muted-foreground">No guardian linked yet.</p>
          ) : (
            <ul className="space-y-3">
              {learner.guardian_links.map((link) => (
                <li key={link.id} className="flex items-center gap-3">
                  <span className="grid size-9 shrink-0 place-items-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                    {initials(link.guardian_name)}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{link.guardian_name}</span>
                    <span className="block truncate text-xs capitalize text-muted-foreground">
                      {link.relationship}
                      {link.guardian_phone ? ` · ${link.guardian_phone}` : ""}
                    </span>
                  </span>
                  {link.is_primary ? <Badge variant="secondary">Primary</Badge> : null}
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <KeyDetails learner={learner} onShowAll={() => onShowTab("details")} />
        <Siblings learnerId={learner.id} />
      </div>
    </div>
  );
}

function AttendanceWeek({ enrolment }: { enrolment?: Enrolment }) {
  const { can } = useAuth();
  const allowed = Boolean(enrolment) && can("attendance.report", "view");
  const week = schoolWeek();
  const today = todayIso();
  const days = useQueries({
    queries: week.map((d) => ({
      queryKey: ["attendance", "summary", enrolment?.id, d.date, d.date],
      queryFn: () => attendanceService.summary(enrolment!.id, d.date, d.date),
      enabled: allowed && d.date <= today,
      retry: false,
    })),
  });

  return (
    <Panel
      title="Attendance this week"
      action={
        can("attendance.report", "view") ? (
          <Link href="/attendance/report" className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
            View history <ArrowRight className="size-3.5" aria-hidden />
          </Link>
        ) : null
      }
    >
      {!allowed ? (
        <p className="text-sm text-muted-foreground">{enrolment ? "You don’t have access to attendance reports." : "Not enrolled in a class."}</p>
      ) : (
        <ol className="grid grid-cols-5 gap-2">
          {week.map((d, i) => {
            const q = days[i];
            const mark = q.data?.totals.find((t) => t.count > 0);
            const future = d.date > today;
            return (
              <li key={d.date} className={cn("rounded-xl bg-muted/60 px-1 py-3 text-center", d.date === today && "ring-2 ring-primary/30")}>
                <p className="text-sm text-muted-foreground">{d.label}</p>
                <p className="mt-2 flex justify-center">
                  {q.isLoading && !future ? (
                    <span className="h-5 w-12 animate-pulse rounded bg-muted" />
                  ) : mark ? (
                    <span className={cn("rounded-md px-1.5 py-0.5 text-xs font-medium", STATUS_TONE[mark.code] ?? "bg-muted")}>{mark.name}</span>
                  ) : (
                    <span className="text-xs text-muted-foreground">{future ? "Not yet" : "Not marked"}</span>
                  )}
                </p>
              </li>
            );
          })}
        </ol>
      )}
    </Panel>
  );
}

function RecentResults({ enrolment }: { enrolment?: Enrolment }) {
  const { allowed, loading, card, hasExam } = useLatestReportCard(enrolment);
  const subjects = (card?.subjects ?? []).filter((s) => s.percentage !== null);

  return (
    <Panel
      title="Recent results"
      action={card ? <span className="text-sm text-muted-foreground">{card.term && !card.exam.includes(card.term) ? `${card.exam} · ${card.term}` : card.exam}</span> : null}
    >
      {!allowed ? (
        <p className="text-sm text-muted-foreground">{enrolment ? "You don’t have access to report cards." : "Not enrolled in a class."}</p>
      ) : loading ? (
        <div className="space-y-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-5 animate-pulse rounded bg-muted" />
          ))}
        </div>
      ) : subjects.length === 0 ? (
        <p className="text-sm text-muted-foreground">{hasExam ? "No marks recorded for this learner yet." : "No published exams this year."}</p>
      ) : (
        <ul className="space-y-2.5">
          {subjects.map((s) => {
            const p = Math.max(0, Math.min(100, Number(s.percentage)));
            return (
              <li key={s.subject} className="grid grid-cols-[minmax(0,9rem)_1fr_3rem] items-center gap-3 text-sm sm:grid-cols-[minmax(0,11rem)_1fr_3rem]">
                <span className="truncate">{s.subject}</span>
                <span className="h-2 overflow-hidden rounded-full bg-muted" role="presentation">
                  <span className={cn("block h-full rounded-full", s.passed ? "bg-indigo-600" : "bg-amber-700")} style={{ width: `${p}%` }} />
                </span>
                <span className="text-end font-semibold tabular-nums">
                  {Math.round(p)}%<span className="sr-only">{s.passed ? ", passed" : ", below pass mark"}</span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

function KeyDetails({ learner, onShowAll }: { learner: LearnerDetail; onShowAll: () => void }) {
  const rows: [string, string][] = [
    ["Date of birth", fmtDate(learner.date_of_birth)],
    ["Gender", learner.gender ? learner.gender[0].toUpperCase() + learner.gender.slice(1) : ""],
    ["Admitted", fmtDate(learner.admitted_on)],
    ["Home language", learner.home_language],
    ["Phone", learner.phone],
    ["Portal login", learner.username ?? ""],
  ];
  const shown = rows.filter(([, v]) => v && v !== "—");
  const empty = personalRows(learner).filter(([, v]) => !v || v === "—").length;

  return (
    <Panel title="Key details">
      <dl className="space-y-2.5 text-sm">
        {shown.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="text-end font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <button type="button" onClick={onShowAll} className="mt-3 text-sm font-medium text-primary hover:underline">
        {empty ? `${empty} empty field${empty === 1 ? "" : "s"} hidden · ` : ""}Show all details
      </button>
    </Panel>
  );
}

function Siblings({ learnerId }: { learnerId: number }) {
  const siblings = useQuery({ queryKey: ["learners", "siblings", learnerId], queryFn: () => learnersService.siblings(learnerId) });
  if (siblings.isLoading || !siblings.data?.length) return null;
  return (
    <Panel title="Siblings on roll">
      <ul className="space-y-2 text-sm">
        {siblings.data.map((s) => (
          <li key={s.id} className="flex justify-between gap-3">
            <Link href={`/learners/${s.id}`} className="font-medium text-primary hover:underline">
              {s.full_name}
            </Link>
            <span className="text-muted-foreground">{s.current_class ?? s.admission_no}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

/* ---------------------------------------------------------------- other tabs */

function personalRows(data: LearnerDetail): [string, string][] {
  return [
    ["Admission no.", data.admission_no],
    ["Date of birth", fmtDate(data.date_of_birth)],
    ["Gender", data.gender],
    ["Nationality", data.nationality],
    ["Country of birth", data.country_of_birth],
    ["Place of birth", data.place_of_birth],
    ["Home language", data.home_language],
    ["Other languages", data.other_languages],
    ["Residential address", data.current_address],
    ["Previous school", data.previous_school],
    ["Admitted on", fmtDate(data.admitted_on)],
    ["Phone", data.phone],
    ["Email", data.email],
    ["Blood group", data.blood_group],
    ["Portal login", data.username ?? ""],
  ];
}

function PersonalDetails({ learner }: { learner: LearnerDetail }) {
  const { can } = useAuth();
  const canChange = can("learners.learner", "change");
  return (
    <Panel title="Personal details">
      <dl className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2">
        {personalRows(learner).map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4 border-b border-dashed pb-2 sm:block sm:border-0 sm:pb-0">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className={cn("font-medium first-letter:uppercase", !value || value === "—" ? "text-muted-foreground/70" : undefined)}>
              {value && value !== "—" ? value : "Not recorded"}
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-5 flex flex-wrap gap-2">
        {canChange ? <EditLearnerDetails learner={learner} /> : null}
        {learner.is_active && !learner.username && canChange && can("administration.user", "approve") ? (
          <ProvisionPortalLogin kind="learners" id={learner.id} name={learner.full_name} />
        ) : null}
      </div>
    </Panel>
  );
}

function Guardians({ learner }: { learner: LearnerDetail }) {
  const { can } = useAuth();
  return (
    <Panel title="Guardians" action={can("learners.guardian", "add") && learner.is_active ? <LinkGuardianDialog learnerId={learner.id} /> : null}>
      {learner.guardian_links.length === 0 ? (
        <EmptyState title="No guardians linked" description="Link a guardian so the school has a contact of record." />
      ) : (
        <ul className="divide-y">
          {learner.guardian_links.map((link) => (
            <li key={link.id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
              <span className="grid size-10 shrink-0 place-items-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
                {initials(link.guardian_name)}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-medium">{link.guardian_name}</span>
                <span className="block text-sm capitalize text-muted-foreground">
                  {link.relationship}
                  {link.guardian_phone ? ` · ${link.guardian_phone}` : ""}
                </span>
                <span className="block text-xs text-muted-foreground">Portal login: {link.guardian_username ?? "Not created"}</span>
              </span>
              <span className="flex flex-wrap items-center gap-2">
                {link.is_primary ? <Badge variant="secondary">Primary</Badge> : null}
                {!link.guardian_username && can("learners.guardian", "change") && can("administration.user", "approve") ? (
                  <ProvisionPortalLogin kind="guardians" id={link.guardian} name={link.guardian_name} />
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function EnrolmentTab({ learner }: { learner: LearnerDetail }) {
  const { can } = useAuth();
  return (
    <Panel title="Enrolment history" action={can("learners.enrolment", "add") && learner.is_active ? <EnrolLearnerDialog learnerId={learner.id} /> : null}>
      {learner.enrolments.length === 0 ? (
        <EmptyState title="Not enrolled yet" description="Enrol this learner into a class for the current academic year." />
      ) : (
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Year</TableHead>
                <TableHead>Class</TableHead>
                <TableHead className="w-24">Roll no.</TableHead>
                <TableHead className="w-36">Enrolled on</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {learner.enrolments.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="font-medium tabular-nums">{e.academic_year_name}</TableCell>
                  <TableCell>{e.class_section_label}</TableCell>
                  <TableCell className="tabular-nums">{e.roll_no || "—"}</TableCell>
                  <TableCell className="tabular-nums text-muted-foreground">{fmtDate(e.enrolled_on)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </Panel>
  );
}
