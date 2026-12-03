"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";
import { academicsService } from "@/services/academics";
import type { AdmissionApplication, LearnerGuardianLink } from "@/types/learners";

export function EditAdmission({ application, guardians }: { application: AdmissionApplication; guardians: LearnerGuardianLink[] }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [year, setYear] = useState(String(application.academic_year));
  const [term, setTerm] = useState(String(application.term));
  const [section, setSection] = useState(String(application.class_section));
  const [level, setLevel] = useState(application.school_level);
  const [kind, setKind] = useState(application.admission_type);
  const [boarding, setBoarding] = useState(application.boarding);
  const [transport, setTransport] = useState(application.transport_required);
  const years = useQuery({ queryKey: ["settings", "academic-years"], queryFn: () => settingsService.listAcademicYears({ page_size: 100 }), enabled: open });
  const terms = useQuery({ queryKey: ["settings", "admission-terms", year], queryFn: () => settingsService.listTerms({ year: Number(year), page_size: 100 }), enabled: open && Boolean(year) });
  const sections = useQuery({ queryKey: ["academics", "class-sections"], queryFn: () => academicsService.listClassSections({ page_size: 200 }), enabled: open });
  const [feeGuardian, setFeeGuardian] = useState(application.fee_responsible_guardian ? String(application.fee_responsible_guardian) : "");
  const [expectedRevision, setExpectedRevision] = useState(application.revision);
  const [form, setForm] = useState({ previous_school_name: application.previous_school_name, previous_grade: application.previous_grade, transfer_reason: application.transfer_reason, academic_summary: application.academic_summary, boarding_requirements: application.boarding_requirements, transport_requirements: application.transport_requirements, remarks: application.remarks });
  const save = useMutation({ mutationFn: () => learnersService.updateApplication(application.id, { ...form, academic_year: Number(year), term: Number(term), class_section: Number(section), school_level: level, admission_type: kind, boarding, transport_required: transport, fee_responsible_guardian: feeGuardian ? Number(feeGuardian) : null, expected_revision: expectedRevision }), onSuccess: () => { toast.success("Draft updated."); void client.invalidateQueries({ queryKey: ["learners"] }); setOpen(false); }, onError: (error) => { if (error instanceof ApiError && error.code === "stale_application") void client.invalidateQueries({ queryKey: ["learners", "applications"] }); const details = error instanceof ApiError && error.details ? Object.values(error.details).flat().join(" ") : ""; toast.error(details || (error instanceof ApiError ? error.message : "Could not update the draft.")); } });
  if (!open) return <Button size="sm" variant="outline" onClick={() => { setYear(String(application.academic_year)); setTerm(String(application.term)); setSection(String(application.class_section)); setLevel(application.school_level); setKind(application.admission_type); setBoarding(application.boarding); setTransport(application.transport_required); setFeeGuardian(application.fee_responsible_guardian ? String(application.fee_responsible_guardian) : ""); setForm({ previous_school_name: application.previous_school_name, previous_grade: application.previous_grade, transfer_reason: application.transfer_reason, academic_summary: application.academic_summary, boarding_requirements: application.boarding_requirements, transport_requirements: application.transport_requirements, remarks: application.remarks }); setExpectedRevision(application.revision); setOpen(true); }}>Edit draft details</Button>;
  const selectClass = "flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm";
  return <div className="grid gap-2 sm:grid-cols-2">
    <div><Label htmlFor={`edit-year-${application.id}`}>Academic year</Label><select id={`edit-year-${application.id}`} className={selectClass} value={year} onChange={(e) => { setYear(e.target.value); setTerm(""); }}><option value="">Select</option>{years.data?.results.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}</select></div>
    <div><Label htmlFor={`edit-term-${application.id}`}>Term</Label><select id={`edit-term-${application.id}`} className={selectClass} value={term} onChange={(e) => setTerm(e.target.value)}><option value="">Select</option>{terms.data?.results.filter((t) => t.year === Number(year)).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></div>
    <div><Label htmlFor={`edit-section-${application.id}`}>Class and stream</Label><select id={`edit-section-${application.id}`} className={selectClass} value={section} onChange={(e) => setSection(e.target.value)}><option value="">Select</option>{sections.data?.results.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></div>
    <div><Label htmlFor={`edit-level-${application.id}`}>School level</Label><select id={`edit-level-${application.id}`} className={selectClass} value={level} onChange={(e) => setLevel(e.target.value as typeof level)}><option value="primary">Primary</option><option value="secondary">Secondary</option></select></div>
    <div><Label htmlFor={`edit-kind-${application.id}`}>Admission type</Label><select id={`edit-kind-${application.id}`} className={selectClass} value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}><option value="new">New</option><option value="transfer">Transfer</option><option value="returning">Returning</option></select></div>
    <label className="flex items-center gap-2"><input type="checkbox" checked={boarding} onChange={(e) => setBoarding(e.target.checked)} /> Boarding requested</label><label className="flex items-center gap-2"><input type="checkbox" checked={transport} onChange={(e) => setTransport(e.target.checked)} /> Transport requested</label>
    {([["previous_school_name", "Previous school"], ["previous_grade", "Previous grade"], ["transfer_reason", "Transfer reason"], ["academic_summary", "Academic summary"], ["boarding_requirements", "Boarding requirements"], ["transport_requirements", "Transport requirements"], ["remarks", "Remarks"]] as const).map(([field, label]) => <div key={field}><Label htmlFor={`app-edit-${application.id}-${field}`}>{label}</Label><Input id={`app-edit-${application.id}-${field}`} value={form[field]} onChange={(event) => setForm({ ...form, [field]: event.target.value })} /></div>)}<div><Label htmlFor={`fee-guardian-${application.id}`}>Guardian responsible for fees</Label><select id={`fee-guardian-${application.id}`} className={selectClass} value={feeGuardian} onChange={(event) => setFeeGuardian(event.target.value)}><option value="">Not recorded</option>{guardians.map((guardian) => <option key={guardian.id} value={guardian.guardian}>{guardian.guardian_name}</option>)}</select></div><div className="flex gap-2 sm:col-span-2"><Button size="sm" disabled={save.isPending || !year || !term || !section} onClick={() => save.mutate()}>Save draft</Button><Button size="sm" variant="outline" onClick={() => setOpen(false)}>Cancel</Button></div></div>;
}
