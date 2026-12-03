"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/providers/auth-provider";
import { admissionDraftParts } from "@/lib/admission-draft.mjs";
import { academicsService } from "@/services/academics";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import { settingsService } from "@/services/settings";
import type { LearnerDetail } from "@/types/learners";
import { AdmissionDocuments } from "./admission-documents";
import { AdmissionFees } from "./admission-fees";
import { AdmissionLogistics } from "./admission-logistics";
import { AdmissionHistory } from "./admission-history";
import { EditAdmission } from "./edit-admission";
import { EditAdmissionConsent } from "./edit-admission-consent";
import { EditAdmissionContacts } from "./edit-admission-contacts";

const selectClass = "flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm";

export function AdmissionApplications({ learner }: { learner: LearnerDetail }) {
  const { can } = useAuth();
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [page, setPage] = useState(1);
  const [year, setYear] = useState("");
  const [term, setTerm] = useState("");
  const [section, setSection] = useState("");
  const [level, setLevel] = useState("");
  const [kind, setKind] = useState("new");
  const [previousSchool, setPreviousSchool] = useState("");
  const [previousGrade, setPreviousGrade] = useState("");
  const [transferReason, setTransferReason] = useState("");
  const [academicSummary, setAcademicSummary] = useState("");
  const [boarding, setBoarding] = useState(false);
  const [transport, setTransport] = useState(false);
  const [boardingInfo, setBoardingInfo] = useState("");
  const [transportInfo, setTransportInfo] = useState("");
  const [contact, setContact] = useState("");
  const [relationship, setRelationship] = useState("");
  const [phone, setPhone] = useState("");
  const [guardian, setGuardian] = useState("");
  const [feeGuardian, setFeeGuardian] = useState("");
  const [version, setVersion] = useState("");
  const [consent, setConsent] = useState(false);
  const [reason, setReason] = useState("");
  const [reasonFor, setReasonFor] = useState<number | null>(null);
  const [decision, setDecision] = useState<"reject" | "return-for-correction">("reject");
  const draftParts = admissionDraftParts({ contact, relationship, phone, guardian, version, consent });

  const canView = can("learners.enrolment", "view");
  const applications = useQuery({ queryKey: ["learners", "applications", learner.id, page], queryFn: () => learnersService.listApplications(learner.id, page), enabled: canView });
  const years = useQuery({ queryKey: ["settings", "academic-years"], queryFn: () => settingsService.listAcademicYears({ page_size: 100 }), enabled: showForm });
  const terms = useQuery({ queryKey: ["settings", "admission-terms", year], queryFn: () => settingsService.listTerms({ year: Number(year), page_size: 100 }), enabled: showForm && Boolean(year) });
  const sections = useQuery({ queryKey: ["academics", "class-sections"], queryFn: () => academicsService.listClassSections({ page_size: 200 }), enabled: showForm });

  const showError = (error: unknown) => {
    if (error instanceof ApiError) {
      const details = error.details ? Object.values(error.details).flat().join(" ") : "";
      toast.error(details || error.message);
    } else toast.error("Could not update the application.");
  };
  const refresh = () => { void queryClient.invalidateQueries({ queryKey: ["learners"] }); };
  const resetForm = () => {
    setShowForm(false); setYear(""); setTerm(""); setSection(""); setLevel(""); setKind("new");
    setPreviousSchool(""); setPreviousGrade(""); setTransferReason(""); setAcademicSummary("");
    setBoarding(false); setTransport(false); setBoardingInfo(""); setTransportInfo("");
    setContact(""); setRelationship(""); setPhone(""); setGuardian(""); setFeeGuardian("");
    setVersion(""); setConsent(false);
  };
  const create = useMutation({
    mutationFn: () => learnersService.createApplication({
      learner: learner.id, academic_year: Number(year), term: Number(term), class_section: Number(section),
      school_level: level, admission_type: kind, previous_school_name: previousSchool, previous_grade: previousGrade,
      transfer_reason: transferReason, academic_summary: academicSummary,
      fee_responsible_guardian: feeGuardian ? Number(feeGuardian) : null,
      boarding, transport_required: transport, boarding_requirements: boarding ? boardingInfo : "", transport_requirements: transport ? transportInfo : "",
      emergency_contacts: draftParts.contacts,
      consents: draftParts.consents,
    }),
    onSuccess: () => { toast.success("Application saved as a draft. Review it before submitting."); resetForm(); setPage(1); refresh(); },
    onError: showError,
  });
  const action = useMutation({
    mutationFn: ({ id, verb }: { id: number; verb: "submit" | "approve" | "reject" | "return-for-correction" }) => learnersService.applicationAction(id, verb, verb === "reject" || verb === "return-for-correction" ? { reason } : {}),
    onSuccess: () => { toast.success("Application updated."); setReason(""); setReasonFor(null); refresh(); },
    onError: showError,
  });

  if (!canView) return null;
  const valid = year && term && section && level && draftParts.valid;
  return <Card className="lg:col-span-2">
    <CardHeader><CardTitle>Admission applications</CardTitle></CardHeader>
    <CardContent className="space-y-4">
      <p className="text-sm text-muted-foreground">An application is reviewed before it creates a class enrolment. Record actual guardian acknowledgements; do not assume consent. Keep medical details in the restricted medical module.</p>
      {applications.isLoading ? <p>Loading applications…</p> : applications.isError ? <p>Could not load applications.</p> : null}
      {applications.data && applications.data.count === 0 ? <p className="text-sm text-muted-foreground">No admission applications recorded.</p> : null}
      {applications.data?.results.map((item) => <div key={item.id} className="space-y-2 rounded-md border p-4 text-sm">
        <p className="font-semibold">Application #{item.id} · {item.status.replace("_", " ")}</p>
        <p>Year: {item.academic_year_name ?? item.academic_year} · Term: {item.term_name ?? item.term} · Class: {item.class_section_label ?? item.class_section} · {item.school_level} · {item.admission_type}</p>
        <p>Boarding: {item.boarding ? `Requested ${item.boarding_requirements}` : "No"} · Transport: {item.transport_required ? `Requested ${item.transport_requirements}` : "No"}</p>
        {item.previous_school_name ? <p>Previous school: {item.previous_school_name} {item.previous_grade}</p> : null}
        {item.transfer_reason ? <p className="whitespace-pre-wrap">Transfer reason: {item.transfer_reason}</p> : null}
        {item.academic_summary ? <p className="whitespace-pre-wrap">Academic summary: {item.academic_summary}</p> : null}
        {item.emergency_contacts.map((person) => <p key={person.priority}>Emergency contact: {person.full_name} · {person.relationship} · {person.phone}</p>)}
        <p>Consent records: {item.consents.map((record) => `${record.kind} (${record.granted ? "granted" : "declined"}, version ${record.version})`).join(", ") || "None"}</p>
        <p>Fee-responsible guardian: {learner.guardian_links.find((link) => link.guardian === item.fee_responsible_guardian)?.guardian_name ?? "Not recorded"}</p>
        {item.rejection_reason ? <p>Rejection reason: {item.rejection_reason}</p> : null}
        {item.document_requirements?.length ? <div><p className="font-medium">Current document requirements</p><ul className="list-disc pl-5">{item.document_requirements.map((rule, index) => <li key={`${rule.document_type}-${rule.required_at}-${index}`}>{rule.label} · required at {rule.required_at}{rule.verification_required ? " · verification required" : ""} · {rule.met ? "met" : "outstanding"}</li>)}</ul></div> : null}
        <AdmissionHistory events={item.events} />
        <AdmissionDocuments application={item.id} draft={item.status === "draft"} />
        {item.status === "approved" && item.enrolment ? <AdmissionFees enrolment={item.enrolment} term={item.term} /> : null}
        {item.status === "approved" ? <AdmissionLogistics learner={learner.id} year={item.academic_year} boarding={item.boarding} transport={item.transport_required} /> : null}
        {item.status === "draft" && can("learners.enrolment", "change") ? <EditAdmission application={item} guardians={learner.guardian_links} /> : null}
        {item.status === "draft" && can("learners.enrolment", "change") ? <EditAdmissionContacts application={item} /> : null}
        {item.status === "draft" && can("learners.enrolment", "change") ? <EditAdmissionConsent application={item} guardians={learner.guardian_links} /> : null}
        <div className="flex flex-wrap gap-2">
          {item.status === "draft" && can("learners.enrolment", "change") ? <Button size="sm" disabled={action.isPending} onClick={() => action.mutate({ id: item.id, verb: "submit" })}>Submit for review</Button> : null}
          {item.status === "review" && can("learners.enrolment", "approve") ? <><Button size="sm" disabled={action.isPending} onClick={() => action.mutate({ id: item.id, verb: "approve" })}>Approve and enrol</Button><Button size="sm" variant="outline" onClick={() => { setDecision("reject"); setReasonFor(item.id); }}>Reject</Button><Button size="sm" variant="outline" onClick={() => { setDecision("return-for-correction"); setReasonFor(item.id); }}>Request corrections</Button></> : null}
        </div>
        {reasonFor === item.id ? <div className="space-y-2"><Label htmlFor={`reject-${item.id}`}>{decision === "reject" ? "Reason for rejection" : "Corrections needed"}</Label><Input id={`reject-${item.id}`} value={reason} onChange={(event) => setReason(event.target.value)} /><Button size="sm" disabled={!reason.trim() || action.isPending} onClick={() => action.mutate({ id: item.id, verb: decision })}>Confirm</Button></div> : null}
      </div>)}
      {applications.data && applications.data.total_pages > 1 ? <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground"><span>Page {applications.data.page} of {applications.data.total_pages} · {applications.data.count} applications</span><Button type="button" aria-label="Previous application page" size="sm" variant="outline" disabled={page <= 1 || applications.isFetching} onClick={() => setPage((current) => current - 1)}>Previous</Button><Button type="button" aria-label="Next application page" size="sm" variant="outline" disabled={page >= applications.data.total_pages || applications.isFetching} onClick={() => setPage((current) => current + 1)}>Next</Button></div> : null}
      {can("learners.enrolment", "add") && !showForm ? <Button variant="outline" onClick={() => setShowForm(true)}>New application</Button> : null}
      {showForm ? <div className="grid gap-3 sm:grid-cols-2">
        <p className="text-sm text-muted-foreground sm:col-span-2">You can save a draft before emergency contacts and acknowledgements are available. Complete them before submission. If you start either section, complete it before saving.</p>
        <div><Label htmlFor="app-year">Academic year *</Label><select id="app-year" className={selectClass} value={year} onChange={(e) => { setYear(e.target.value); setTerm(""); }}><option value="">Select year</option>{years.data?.results.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}</select></div>
        <div><Label htmlFor="app-term">Term *</Label><select id="app-term" className={selectClass} value={term} onChange={(e) => setTerm(e.target.value)}><option value="">Select term</option>{terms.data?.results.filter((t) => t.year === Number(year)).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></div>
        <div><Label htmlFor="app-class">Class and stream *</Label><select id="app-class" className={selectClass} value={section} onChange={(e) => setSection(e.target.value)}><option value="">Select class</option>{sections.data?.results.filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select></div>
        <div><Label htmlFor="app-level">School level *</Label><select id="app-level" className={selectClass} value={level} onChange={(e) => setLevel(e.target.value)}><option value="">Select level</option><option value="primary">Primary</option><option value="secondary">Secondary</option></select></div>
        <div><Label htmlFor="app-kind">Admission type</Label><select id="app-kind" className={selectClass} value={kind} onChange={(e) => { setKind(e.target.value); if (e.target.value !== "transfer") setTransferReason(""); }}><option value="new">New</option><option value="transfer">Transfer</option><option value="returning">Returning</option></select></div>
        <div><Label htmlFor="app-school">Previous school {kind === "transfer" ? "(required before submission)" : ""}</Label><Input id="app-school" value={previousSchool} onChange={(e) => setPreviousSchool(e.target.value)} /></div>
        <div><Label htmlFor="app-grade">Previous grade or form</Label><Input id="app-grade" value={previousGrade} onChange={(e) => setPreviousGrade(e.target.value)} /></div>
        {kind === "transfer" ? <div className="sm:col-span-2"><Label htmlFor="app-transfer-reason">Reason for transfer</Label><Textarea id="app-transfer-reason" value={transferReason} onChange={(e) => setTransferReason(e.target.value)} /></div> : null}
        <div className="sm:col-span-2"><Label htmlFor="app-academic-summary">Previous academic information</Label><Textarea id="app-academic-summary" value={academicSummary} onChange={(e) => setAcademicSummary(e.target.value)} /><p className="mt-1 text-xs text-muted-foreground">Record relevant academic information. Keep medical details in the restricted medical module.</p></div>
        <div><Label htmlFor="app-contact">Emergency contact name</Label><Input id="app-contact" value={contact} onChange={(e) => setContact(e.target.value)} /></div>
        <div><Label htmlFor="app-relationship">Contact relationship</Label><Input id="app-relationship" value={relationship} onChange={(e) => setRelationship(e.target.value)} /></div>
        <div><Label htmlFor="app-phone">Contact phone</Label><Input id="app-phone" value={phone} onChange={(e) => setPhone(e.target.value)} /></div>
        <div><Label htmlFor="app-guardian">Consenting guardian</Label><select id="app-guardian" className={selectClass} value={guardian} onChange={(e) => { setGuardian(e.target.value); setConsent(false); }}><option value="">Select linked guardian</option>{learner.guardian_links.map((g) => <option key={g.id} value={g.guardian}>{g.guardian_name}</option>)}</select></div>
        <div><Label htmlFor="app-fee-guardian">Guardian responsible for fees</Label><select id="app-fee-guardian" className={selectClass} value={feeGuardian} onChange={(e) => setFeeGuardian(e.target.value)}><option value="">Not recorded</option>{learner.guardian_links.map((g) => <option key={g.id} value={g.guardian}>{g.guardian_name}</option>)}</select></div>
        <div><Label htmlFor="app-version">Consent document version</Label><Input id="app-version" value={version} onChange={(e) => { setVersion(e.target.value); setConsent(false); }} /></div>
        <label className="flex items-center gap-2 sm:col-span-2"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> The selected guardian has acknowledged enrolment, school rules and the privacy notice for this version.</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={boarding} onChange={(e) => setBoarding(e.target.checked)} /> Boarding requested</label>
        {boarding ? <div><Label htmlFor="app-boarding">Boarding requirements</Label><Input id="app-boarding" value={boardingInfo} onChange={(e) => setBoardingInfo(e.target.value)} /></div> : null}
        <label className="flex items-center gap-2"><input type="checkbox" checked={transport} onChange={(e) => setTransport(e.target.checked)} /> Transport requested</label>
        {transport ? <div><Label htmlFor="app-transport">Transport requirements</Label><Input id="app-transport" value={transportInfo} onChange={(e) => setTransportInfo(e.target.value)} /></div> : null}
        <div className="flex gap-2 sm:col-span-2"><Button disabled={!valid || create.isPending} onClick={() => create.mutate()}>Save draft</Button><Button variant="outline" disabled={create.isPending} onClick={resetForm}>Cancel</Button></div>
      </div> : null}
    </CardContent>
  </Card>;
}
