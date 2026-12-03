"use client";

/**
 * Prepare, comment on, publish and print report cards in the design-pack
 * layouts (primary/secondary, term/annual).
 *
 * Drafts are drawn live from the marks register and marked DRAFT. Publishing
 * freezes the values, comments and pages; a published report is corrected by
 * a new version, never edited (BR-EXM-011, BR-EXM-012). Absent and missing
 * marks are shown as such and never counted as zero (BR-EXM-014).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FilePlus2, Printer, Send, Undo2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { flushSync } from "react-dom";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState, ErrorState, TableSkeleton } from "@/components/shared/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { printWhenImagesReady, SvgImage } from "@/features/certificates/svg-image";
import { useAuth } from "@/providers/auth-provider";
import { academicsService } from "@/services/academics";
import { ApiError } from "@/services/client";
import { examinationsService } from "@/services/examinations";
import { settingsService } from "@/services/settings";
import type { ReportDocument, ReportKind, ReportLevel, ReportStatus } from "@/types/examinations";

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

const STATUS_BADGE: Record<ReportStatus, { label: string; variant: "outline" | "secondary" | "default" }> = {
  draft: { label: "Draft", variant: "outline" },
  published: { label: "Published", variant: "default" },
  superseded: { label: "Superseded", variant: "secondary" },
};

/** Every page of one or more reports, at true A4 size. */
function PrintReports({ pages }: { pages: string[] }) {
  return (
    <article className="print-region print-a4-portrait hidden bg-white print:block">
      {pages.map((svg, index) => (
        <SvgImage key={index} svg={svg} alt={`Report page ${index + 1}`} className="report-print-page" />
      ))}
    </article>
  );
}

function ReportEditor({ card, onChanged }: { card: ReportDocument; onChanged: () => void }) {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const draft = card.status === "draft";
  const [notes, setNotes] = useState(card.notes);
  const [teacher, setTeacher] = useState(card.class_teacher_comment);
  const [head, setHead] = useState(card.headteacher_comment);
  const [nextTerm, setNextTerm] = useState(card.next_term_begins ?? "");
  const [reason, setReason] = useState("");
  const [printPages, setPrintPages] = useState<string[] | null>(null);

  useEffect(() => {
    const clear = () => setPrintPages(null);
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, []);

  const pages = useQuery({
    queryKey: ["examinations", "report-docs", card.id, "pages", card.status],
    queryFn: () => examinationsService.reportPages(card.id),
  });

  const dirty =
    notes !== card.notes || teacher !== card.class_teacher_comment || head !== card.headteacher_comment ||
    nextTerm !== (card.next_term_begins ?? "");

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["examinations", "report-docs"] });
    onChanged();
  };

  const save = useMutation({
    mutationFn: () =>
      examinationsService.updateReportDoc(card.id, {
        notes, class_teacher_comment: teacher, headteacher_comment: head, next_term_begins: nextTerm || null,
      }),
    onSuccess: () => { toast.success("Draft saved."); refresh(); },
    onError: (error) => toast.error(message(error, "Could not save the draft.")),
  });

  const publish = useMutation({
    mutationFn: () => examinationsService.publishReport(card.id),
    onSuccess: (doc) => { toast.success(`${doc.learner}'s report is published.`); refresh(); },
    onError: (error) => toast.error(message(error, "Could not publish this report.")),
  });

  const correct = useMutation({
    mutationFn: () => examinationsService.correctReport(card.id, reason),
    onSuccess: (doc) => { toast.success(`Correction started as version ${doc.version}.`); setReason(""); refresh(); },
    onError: (error) => toast.error(message(error, "Could not start a correction.")),
  });

  async function print() {
    if (!pages.data) return;
    flushSync(() => setPrintPages(pages.data.pages));
    await printWhenImagesReady();
  }

  const notesLabel = card.level === "primary" ? "Learning habits" : "Academic guidance";

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 space-y-0">
        <div>
          <CardTitle className="text-base">{card.learner}</CardTitle>
          <p className="text-xs text-muted-foreground">
            {card.admission_no} · {card.class_section} · version {card.version}
            {card.correction_reason ? ` · correcting: ${card.correction_reason}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={STATUS_BADGE[card.status].variant}>{STATUS_BADGE[card.status].label}</Badge>
          <Button size="sm" variant="outline" onClick={() => void print()} disabled={!pages.data}>
            <Printer className="size-4" aria-hidden /> Print
          </Button>
        </div>
      </CardHeader>
      <CardContent className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-3">
          {pages.isLoading ? (
            <div className="aspect-[210/297] animate-pulse rounded-md bg-muted" />
          ) : pages.isError ? (
            <ErrorState message={message(pages.error, "Could not draw this report.")} onRetry={() => pages.refetch()} />
          ) : (
            pages.data?.pages.map((svg, index) => (
              <SvgImage key={index} svg={svg} alt={`${card.learner}'s report, page ${index + 1}`}
                className="w-full rounded-md border bg-white shadow-sm" />
            ))
          )}
          {draft ? (
            <p className="text-xs text-muted-foreground">Draft pages are drawn from the marks register as it is now. Save comments to see them here.</p>
          ) : (
            <p className="text-xs text-muted-foreground">
              Frozen on {card.published_on ?? "—"}{card.published_by_name ? ` by ${card.published_by_name}` : ""}. Fingerprint {card.artwork_sha256.slice(0, 12)}…
            </p>
          )}
        </div>

        <div className="space-y-4">
          {draft ? (
            <>
              <div className="space-y-2">
                <Label htmlFor="rc-notes">{notesLabel}</Label>
                <Textarea id="rc-notes" rows={3} maxLength={1200} value={notes} onChange={(e) => setNotes(e.target.value)} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="rc-teacher">Class teacher comment</Label>
                <Textarea id="rc-teacher" rows={3} maxLength={1200} value={teacher} onChange={(e) => setTeacher(e.target.value)} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="rc-head">Headteacher comment</Label>
                <Textarea id="rc-head" rows={3} maxLength={1200} value={head} onChange={(e) => setHead(e.target.value)} />
              </div>
              <div className="space-y-2">
                <Label htmlFor="rc-next">Next term begins (optional)</Label>
                <Input id="rc-next" type="date" value={nextTerm} onChange={(e) => setNextTerm(e.target.value)} />
              </div>
              <Button className="w-full" variant="outline" onClick={() => save.mutate()} disabled={!dirty || save.isPending}>
                Save draft
              </Button>
              {can("examinations.report_card", "approve") ? (
                <Button className="w-full" onClick={() => publish.mutate()} disabled={dirty || publish.isPending}>
                  <Send className="size-4" aria-hidden /> Publish
                </Button>
              ) : (
                <p className="text-xs text-muted-foreground">Publishing needs report-card approval.</p>
              )}
              {dirty ? <p className="text-xs text-amber-700">Save your changes before publishing.</p> : null}
              <p className="text-xs text-muted-foreground">Publishing freezes the marks, comments and pages. Later changes need a correction.</p>
            </>
          ) : card.status === "published" && can("examinations.report_card", "approve") ? (
            <div className="space-y-2">
              <Label htmlFor="rc-reason">Correct this report</Label>
              <Textarea id="rc-reason" rows={3} maxLength={400} value={reason} onChange={(e) => setReason(e.target.value)}
                placeholder="Why it needs correcting" />
              <Button className="w-full" variant="outline" onClick={() => correct.mutate()} disabled={!reason.trim() || correct.isPending}>
                <Undo2 className="size-4" aria-hidden /> Start correction
              </Button>
              <p className="text-xs text-muted-foreground">The published report stays in force until the corrected version is published.</p>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              {card.status === "superseded" ? "Replaced by a later version. Kept on record." : "Published."}
            </p>
          )}
        </div>
      </CardContent>
      {printPages ? <PrintReports pages={printPages} /> : null}
    </Card>
  );
}

export default function PublishReportCardsPage() {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<ReportKind>("term");
  const [level, setLevel] = useState<ReportLevel>("secondary");
  const [classId, setClassId] = useState("");
  const [examId, setExamId] = useState("");
  const [annualExams, setAnnualExams] = useState<number[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [batchPages, setBatchPages] = useState<string[] | null>(null);
  const [batchLoading, setBatchLoading] = useState(false);

  useEffect(() => {
    const clear = () => setBatchPages(null);
    window.addEventListener("afterprint", clear);
    return () => window.removeEventListener("afterprint", clear);
  }, []);

  const context = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext, staleTime: 5 * 60_000 });
  const yearId = context.data?.academic_year?.id;

  const classes = useQuery({
    queryKey: ["academics", "class-sections", "active"],
    queryFn: () => academicsService.listClassSections({ is_active: true, page_size: 200 }),
  });
  const exams = useQuery({
    queryKey: ["examinations", "exams", "published", yearId],
    queryFn: () => examinationsService.listExams({ academic_year: yearId, is_published: true, page_size: 100 }),
    enabled: yearId !== undefined,
  });

  const filters = useMemo(() => ({
    enrolment__class_section: classId || undefined,
    academic_year: yearId,
    kind,
    exam: kind === "term" ? examId || undefined : undefined,
    page_size: 200,
    ordering: "enrolment__roll_no",
  }), [classId, yearId, kind, examId]);

  const ready = classId !== "" && (kind === "term" ? examId !== "" : annualExams.length > 0);

  const reports = useQuery({
    queryKey: ["examinations", "report-docs", filters],
    queryFn: () => examinationsService.listReportDocs(filters),
    enabled: ready,
  });

  const prepare = useMutation({
    mutationFn: () =>
      examinationsService.prepareReports({
        kind, level, class_section: Number(classId), academic_year: yearId,
        ...(kind === "term" ? { exam: Number(examId) } : { exams: annualExams }),
      }),
    onSuccess: (result) => {
      toast.success(`${result.created} draft(s) prepared, ${result.existing} already there.`);
      for (const skip of result.skipped) toast.info(`${skip.learner}: ${skip.reason}`);
      void queryClient.invalidateQueries({ queryKey: ["examinations", "report-docs"] });
    },
    onError: (error) => toast.error(message(error, "Could not prepare the reports.")),
  });

  const rows = (reports.data?.results ?? []).filter((row) => kind === "term" || annualExams.every((id) => row.annual_exams.includes(id)));
  const current = rows.find((row) => row.id === selected) ?? null;
  const publishedRows = rows.filter((row) => row.status === "published");

  async function printPublished() {
    setBatchLoading(true);
    try {
      const all = await Promise.all(publishedRows.map((row) => examinationsService.reportPages(row.id)));
      flushSync(() => setBatchPages(all.flatMap((result) => result.pages)));
      await printWhenImagesReady();
    } catch (error) {
      toast.error(message(error, "Could not load the reports for printing."));
    } finally {
      setBatchLoading(false);
    }
  }

  const examRows = exams.data?.results ?? [];

  return (
    <>
      <PageHeader
        title="Publish report cards"
        description="Prepare drafts from published exams, add comments, then publish. Published reports are frozen."
        crumbs={[{ label: "Examinations" }, { label: "Report Cards", href: "/examinations/report-cards" }, { label: "Publish" }]}
      />

      <Card className="mb-6">
        <CardContent className="grid gap-4 pt-6 md:grid-cols-2 xl:grid-cols-4">
          <div className="space-y-2">
            <Label htmlFor="rp-kind">Report</Label>
            <Select value={kind} onValueChange={(v) => { setKind(v as ReportKind); setSelected(null); }}>
              <SelectTrigger id="rp-kind"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="term">Term report</SelectItem>
                <SelectItem value="annual">Annual report</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="rp-level">Layout</Label>
            <Select value={level} onValueChange={(v) => setLevel(v as ReportLevel)}>
              <SelectTrigger id="rp-level"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="primary">Primary (learning habits)</SelectItem>
                <SelectItem value="secondary">Secondary (academic guidance)</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="rp-class">Class</Label>
            <Select value={classId} onValueChange={(v) => { setClassId(v); setSelected(null); }}>
              <SelectTrigger id="rp-class"><SelectValue placeholder="Choose a class" /></SelectTrigger>
              <SelectContent>
                {(classes.data?.results ?? []).map((c) => <SelectItem key={c.id} value={String(c.id)}>{c.label}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          {kind === "term" ? (
            <div className="space-y-2">
              <Label htmlFor="rp-exam">Published exam</Label>
              <Select value={examId} onValueChange={(v) => { setExamId(v); setSelected(null); }}>
                <SelectTrigger id="rp-exam"><SelectValue placeholder={examRows.length ? "Choose an exam" : "No published exams"} /></SelectTrigger>
                <SelectContent>
                  {examRows.map((e) => <SelectItem key={e.id} value={String(e.id)}>{e.name}{e.term_name ? ` · ${e.term_name}` : ""}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          ) : (
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium">One exam per term</legend>
              {examRows.length === 0 ? <p className="text-xs text-muted-foreground">No published exams this year.</p> : null}
              {examRows.map((e) => (
                <label key={e.id} className="flex items-center gap-2 text-sm">
                  <Checkbox
                    checked={annualExams.includes(e.id)}
                    onCheckedChange={(on) => setAnnualExams((list) => on ? [...list, e.id] : list.filter((id) => id !== e.id))}
                  />
                  {e.name}{e.term_name ? ` · ${e.term_name}` : " · no term"}
                </label>
              ))}
            </fieldset>
          )}
        </CardContent>
        <CardContent className="flex flex-wrap items-center gap-2 border-t pt-4">
          {can("examinations.report_card", "add") ? (
            <Button onClick={() => prepare.mutate()} disabled={!ready || prepare.isPending || yearId === undefined}>
              <FilePlus2 className="size-4" aria-hidden /> Prepare drafts for the class
            </Button>
          ) : null}
          <Button variant="outline" onClick={() => void printPublished()} disabled={publishedRows.length === 0 || batchLoading}>
            <Printer className="size-4" aria-hidden /> {batchLoading ? "Preparing…" : `Print published (${publishedRows.length})`}
          </Button>
          <p className="text-xs text-muted-foreground">Preparing again is safe: existing drafts are kept, published reports are skipped.</p>
        </CardContent>
      </Card>

      {!ready ? (
        <EmptyState title="Choose a class and exam" description="Reports draw only on published exams." />
      ) : reports.isLoading ? (
        <TableSkeleton rows={6} columns={4} />
      ) : reports.isError ? (
        <ErrorState message="Could not load the reports." onRetry={() => reports.refetch()} />
      ) : rows.length === 0 ? (
        <EmptyState title="No reports yet" description="Prepare drafts for the class to begin." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <div className="overflow-x-auto rounded-md border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Learner</TableHead>
                  <TableHead className="w-24">Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => (
                  <TableRow key={row.id} data-state={row.id === selected ? "selected" : undefined}
                    className="cursor-pointer" onClick={() => setSelected(row.id)}>
                    <TableCell>
                      <button type="button" className="text-left font-medium hover:underline" onClick={() => setSelected(row.id)}>
                        {row.learner}
                      </button>
                      <p className="text-xs text-muted-foreground">{row.admission_no}{row.version > 1 ? ` · v${row.version}` : ""}</p>
                    </TableCell>
                    <TableCell>
                      <Badge variant={STATUS_BADGE[row.status].variant}>{STATUS_BADGE[row.status].label}</Badge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          {current ? (
            <ReportEditor key={`${current.id}-${current.status}`} card={current} onChanged={() => undefined} />
          ) : (
            <EmptyState title="Choose a learner" description="Their report opens here." />
          )}
        </div>
      )}
      {batchPages ? <PrintReports pages={batchPages} /> : null}
    </>
  );
}
