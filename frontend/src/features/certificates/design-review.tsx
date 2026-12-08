"use client";

/**
 * Review controls for a certificate or ID-card design (BR-CRT-020..023):
 * its status, the next steps the user may take, and its history.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/providers/auth-provider";
import { certificatesService, type ReviewStep } from "@/services/certificates";
import { ApiError } from "@/services/client";
import type { CertificateTemplate, IdCardTemplate, TemplateEvent } from "@/types/certificates";

type Design = CertificateTemplate | IdCardTemplate;
type Kind = "designs" | "id-card-designs";

const STEPS: Record<ReviewStep, { label: string; title: string; description: string; noteLabel: string; noteRequired?: boolean }> = {
  submit: {
    label: "Submit for review",
    title: "Submit for review",
    description: "Someone with approval rights, who did not write this version, will review it. It cannot be issued until it is approved.",
    noteLabel: "Note for the reviewer (optional)",
  },
  withdraw: {
    label: "Withdraw from review",
    title: "Withdraw from review",
    description: "The design goes back to draft so it can be changed.",
    noteLabel: "Reason (optional)",
  },
  approve: {
    label: "Approve",
    title: "Approve this design",
    description: "Once approved, documents can be issued from it. Any later change to what it prints sends it back to draft.",
    noteLabel: "Note (optional)",
  },
  return: {
    label: "Return for changes",
    title: "Return for changes",
    description: "The design goes back to draft. Say what needs to change.",
    noteLabel: "What needs to change",
    noteRequired: true,
  },
  retire: {
    label: "Retire",
    title: "Retire this design",
    description: "It will no longer be offered for issuing. Documents already issued from it are not affected, and it can be reinstated later.",
    noteLabel: "Reason (optional)",
  },
  reinstate: {
    label: "Reinstate",
    title: "Reinstate this design",
    description: "It can be issued again under the approval it already has.",
    noteLabel: "Reason (optional)",
  },
};

export function DesignStatusBadge({ design }: { design: Design }) {
  if (!design.is_active) return <Badge variant="secondary">Retired</Badge>;
  if (design.status === "approved") return <Badge variant="success">Approved</Badge>;
  if (design.status === "in_review") return <Badge variant="warning">In review</Badge>;
  return <Badge variant="outline">Draft</Badge>;
}

function availableSteps(design: Design, canChange: boolean, canApprove: boolean): ReviewStep[] {
  const steps: ReviewStep[] = [];
  if (!design.is_active) return canChange ? ["reinstate"] : [];
  if (design.status === "draft" && canChange) steps.push("submit");
  if (design.status === "in_review") {
    if (canApprove) steps.push("approve", "return");
    if (canChange) steps.push("withdraw");
  }
  if (design.status !== "in_review" && canChange) steps.push("retire");
  return steps;
}

function when(iso: string) {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function HistoryList({ kind, id }: { kind: Kind; id: number }) {
  const history = useQuery({
    queryKey: ["certificates", kind, id, "history"],
    queryFn: () => certificatesService.designHistory(kind, id),
  });
  if (history.isLoading) return <p className="text-sm text-muted-foreground">Loading history…</p>;
  if (history.isError) return <p className="text-sm text-destructive">Could not load the history.</p>;
  const events = [...(history.data ?? [])].reverse();
  return (
    <ol className="max-h-80 space-y-3 overflow-auto">
      {events.map((e: TemplateEvent) => (
        <li key={e.id} className="border-s-2 ps-3">
          <p className="text-sm font-medium">{e.action_display}</p>
          <p className="text-xs text-muted-foreground">
            {e.actor_name || "Unknown user"} · {when(e.created_at)} · now {e.status_display.toLowerCase()}
          </p>
          {e.fields.length ? (
            <p className="text-xs text-muted-foreground">Changed: {e.fields.map((f) => f.replaceAll("_", " ")).join(", ")}</p>
          ) : null}
          {e.note ? <p className="mt-1 text-sm">“{e.note}”</p> : null}
        </li>
      ))}
    </ol>
  );
}

export function DesignReview({ design, kind, module }: { design: Design; kind: Kind; module: string }) {
  const queryClient = useQueryClient();
  const { can } = useAuth();
  const [step, setStep] = useState<ReviewStep | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [note, setNote] = useState("");

  const steps = availableSteps(design, can(module, "change"), can(module, "approve"));

  const run = useMutation({
    mutationFn: (s: ReviewStep) => certificatesService.reviewStep(kind, design.id, s, note.trim()),
    onSuccess: (_, s) => {
      toast.success(`${design.name}: ${STEPS[s].label.toLowerCase()} done.`);
      setStep(null);
      setNote("");
      void queryClient.invalidateQueries({ queryKey: ["certificates"] });
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "That step could not be completed."),
  });

  const info = step ? STEPS[step] : null;
  const last = design.last_event;

  return (
    <div className="flex flex-col items-start gap-1">
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="sm" className="h-7 gap-1 px-1" aria-label={`Review ${design.name}`}>
            <DesignStatusBadge design={design} />
            <ChevronDown className="size-3.5 text-muted-foreground" aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          {steps.map((s) => (
            <DropdownMenuItem key={s} onSelect={() => setStep(s)}>
              {STEPS[s].label}…
            </DropdownMenuItem>
          ))}
          {steps.length ? <DropdownMenuSeparator /> : null}
          <DropdownMenuItem onSelect={() => setShowHistory(true)}>History</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {last && last.action === "returned" && design.status === "draft" ? (
        <p className="max-w-56 text-xs text-amber-700" title={last.note}>
          Returned: {last.note}
        </p>
      ) : null}

      {info && step ? (
        <Dialog open onOpenChange={(open) => !open && (setStep(null), setNote(""))}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                {info.title}: {design.name}
              </DialogTitle>
              <DialogDescription>{info.description}</DialogDescription>
            </DialogHeader>
            <form
              className="space-y-4"
              onSubmit={(event) => {
                event.preventDefault();
                if (!info.noteRequired || note.trim()) run.mutate(step);
              }}
            >
              <div className="space-y-2">
                <Label htmlFor="review-note">{info.noteLabel}</Label>
                <Textarea id="review-note" value={note} maxLength={500} rows={3} onChange={(e) => setNote(e.target.value)} />
              </div>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => (setStep(null), setNote(""))}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant={step === "retire" ? "destructive" : "default"}
                  disabled={run.isPending || (!!info.noteRequired && !note.trim())}
                >
                  {run.isPending ? "Working…" : info.label}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      ) : null}

      {showHistory ? (
        <Dialog open onOpenChange={setShowHistory}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>History: {design.name}</DialogTitle>
              <DialogDescription>Every review step, newest first.</DialogDescription>
            </DialogHeader>
            <HistoryList kind={kind} id={design.id} />
          </DialogContent>
        </Dialog>
      ) : null}
    </div>
  );
}
