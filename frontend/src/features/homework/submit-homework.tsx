"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { api, ApiError } from "@/services/client";

export function SubmitHomework({ id }: { id: number }) {
  const [answer, setAnswer] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const submit = useMutation({ mutationFn: () => { const data = new FormData(); data.append("answer", answer); if (file) data.append("attachment", file); return api.post(`/homework/homework/${id}/submit/`, data); },
    onSuccess: () => { toast.success("Homework submitted."); setOpen(false); setAnswer(""); setFile(null); void queryClient.invalidateQueries({ queryKey: ["personal-portal"] }); void queryClient.invalidateQueries({ queryKey: ["personal-history"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not submit homework.") });
  if (!open) return <Button className="mt-2" variant="outline" size="sm" onClick={() => setOpen(true)}>Submit homework</Button>;
  return <form className="mt-3 space-y-2" onSubmit={(event) => { event.preventDefault(); submit.mutate(); }}><Label htmlFor={`answer-${id}`}>Your answer</Label><Textarea id={`answer-${id}`} maxLength={10000} value={answer} onChange={(event) => setAnswer(event.target.value)} /><Label htmlFor={`submission-file-${id}`}>Attachment (optional, up to 25 MB)</Label><Input id={`submission-file-${id}`} type="file" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /><p className="text-xs text-muted-foreground">You can submit once. Check your answer and file before sending.</p><div className="flex gap-2"><Button size="sm" type="submit" disabled={submit.isPending || (!answer.trim() && !file)}>{submit.isPending ? "Submitting…" : "Send submission"}</Button><Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button></div></form>;
}
