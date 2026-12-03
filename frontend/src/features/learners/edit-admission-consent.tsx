"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import type { AdmissionApplication, LearnerGuardianLink } from "@/types/learners";

export function EditAdmissionConsent({ application, guardians }: { application: AdmissionApplication; guardians: LearnerGuardianLink[] }) {
  const client = useQueryClient();
  const [kind, setKind] = useState("");
  const [guardian, setGuardian] = useState("");
  const [decision, setDecision] = useState("");
  const [version, setVersion] = useState("");
  const [expectedConsent, setExpectedConsent] = useState<{ id: number; revision: number } | null>(null);
  const save = useMutation({ mutationFn: () => learnersService.recordApplicationConsent(application.id, { guardian: Number(guardian), kind, granted: decision === "granted", version: version.trim(), expected_consent_id: expectedConsent?.id ?? null, expected_consent_revision: expectedConsent?.revision ?? null }), onSuccess: () => { toast.success("Consent decision recorded."); void client.invalidateQueries({ queryKey: ["learners"] }); setKind(""); setGuardian(""); setDecision(""); setVersion(""); setExpectedConsent(null); }, onError: (error) => { if (error instanceof ApiError && error.code === "stale_application") { void client.invalidateQueries({ queryKey: ["learners", "applications"] }); setKind(""); } const detail = error instanceof ApiError && error.details ? Object.values(error.details).flat().join(" ") : ""; toast.error(detail || (error instanceof ApiError ? error.message : "Could not record consent.")); } });
  return <details className="border-t pt-3"><summary>Record or update a consent</summary><div className="mt-2 grid gap-2 sm:grid-cols-2">
    <div><Label htmlFor={`consent-kind-${application.id}`}>Consent type</Label><select id={`consent-kind-${application.id}`} className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={kind} onChange={(e) => { const selected = e.target.value; setKind(selected); const previous = application.consents.find((item) => item.kind === selected); setExpectedConsent(previous ? { id: previous.id, revision: previous.revision } : null); }}><option value="">Select</option><option value="enrolment">Enrolment</option><option value="rules">School rules</option><option value="privacy">Privacy notice</option><option value="medical">Emergency medical treatment</option><option value="media">Image or media publication</option><option value="trip">Educational trips</option></select></div>
    <div><Label htmlFor={`consent-guardian-${application.id}`}>Guardian</Label><select id={`consent-guardian-${application.id}`} className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={guardian} onChange={(e) => setGuardian(e.target.value)}><option value="">Select</option>{guardians.map((g) => <option key={g.id} value={g.guardian}>{g.guardian_name}</option>)}</select></div>
    <div><Label htmlFor={`consent-decision-${application.id}`}>Guardian decision</Label><select id={`consent-decision-${application.id}`} className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={decision} onChange={(e) => setDecision(e.target.value)}><option value="">Select</option><option value="granted">Granted</option><option value="declined">Declined</option></select></div>
    <div><Label htmlFor={`consent-version-${application.id}`}>Consent document version</Label><Input id={`consent-version-${application.id}`} value={version} onChange={(e) => setVersion(e.target.value)} /></div>
    <p className="text-muted-foreground sm:col-span-2">Record the guardian’s actual decision and the version they received.</p><Button size="sm" disabled={!kind || !guardian || !decision || !version.trim() || save.isPending} onClick={() => save.mutate()}>Record decision</Button>
  </div></details>;
}
