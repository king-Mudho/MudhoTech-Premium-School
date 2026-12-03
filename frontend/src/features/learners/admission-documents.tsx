"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/providers/auth-provider";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";

export function AdmissionDocuments({ application, draft }: { application: number; draft: boolean }) {
  const { can } = useAuth();
  const client = useQueryClient();
  const [title, setTitle] = useState("");
  const [kind, setKind] = useState("birth_certificate");
  const [file, setFile] = useState<File | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);
  const [page, setPage] = useState(1);
  const canView = can("learners.document", "view");
  const key = ["learners", "application-documents", application];
  const documents = useQuery({ queryKey: [...key, page], queryFn: () => learnersService.listApplicationDocuments(application, page), enabled: canView });
  const refresh = () => { void client.invalidateQueries({ queryKey: key }); void client.invalidateQueries({ queryKey: ["learners", "applications"] }); };
  const fail = (error: unknown) => { const details = error instanceof ApiError && error.details ? Object.values(error.details).flat().join(" ") : ""; toast.error(details || (error instanceof ApiError ? error.message : "Document request failed.")); };
  const upload = useMutation({
    mutationFn: () => {
      const data = new FormData();
      data.set("application", String(application));
      data.set("title", title.trim());
      data.set("document_type", kind);
      if (file) data.set("file", file);
      return learnersService.uploadApplicationDocument(data);
    },
    onSuccess: () => { setTitle(""); setFile(null); setFileInputKey((key) => key + 1); setPage(1); toast.success("Document uploaded privately."); refresh(); },
    onError: fail,
  });
  const verify = useMutation({ mutationFn: learnersService.verifyApplicationDocument, onSuccess: () => { toast.success("Document marked verified."); refresh(); }, onError: fail });
  if (!canView) return null;
  return <div className="space-y-2 border-t pt-3">
    <p className="font-semibold">Admission documents</p>
    {documents.isLoading ? <p>Loading documents…</p> : documents.isError ? <p>Could not load documents.</p> : null}
    {documents.data && documents.data.count === 0 ? <p className="text-muted-foreground">No admission documents uploaded.</p> : null}
    {documents.data?.results.map((document) => <div key={document.id} className="flex flex-wrap items-center gap-2">
      <a className="underline" href={learnersService.applicationDocumentDownloadUrl(document.id)}>{document.title}</a>
      <span>({document.document_type.replaceAll("_", " ")}; {document.verified_at ? "verified" : "not verified"})</span>
      {!document.verified_at && can("learners.document", "change") && can("learners.enrolment", "approve") ? <Button size="sm" variant="outline" disabled={verify.isPending} onClick={() => verify.mutate(document.id)}>Mark verified</Button> : null}
    </div>)}
    {documents.data && documents.data.total_pages > 1 ? <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground"><span>Page {documents.data.page} of {documents.data.total_pages} · {documents.data.count} documents</span><Button type="button" aria-label="Previous document page" size="sm" variant="outline" disabled={page <= 1 || documents.isFetching} onClick={() => setPage((current) => current - 1)}>Previous</Button><Button type="button" aria-label="Next document page" size="sm" variant="outline" disabled={page >= documents.data.total_pages || documents.isFetching} onClick={() => setPage((current) => current + 1)}>Next</Button></div> : null}
    {draft && can("learners.document", "add") ? <div className="grid gap-2 sm:grid-cols-2">
      <div><Label htmlFor={`doc-type-${application}`}>Document type</Label><select id={`doc-type-${application}`} className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={kind} onChange={(e) => setKind(e.target.value)}>{[["birth_certificate", "Birth certificate"], ["photo", "Photograph"], ["guardian_id", "Guardian ID"], ["school_report", "Previous school report"], ["transfer_letter", "Transfer letter"], ["exam_results", "Exam results"], ["residence", "Proof of residence"], ["guardianship", "Guardianship document"], ["application_form", "Application form"], ["consent", "Consent form"], ["other", "Other"]].map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></div>
      <div><Label htmlFor={`doc-title-${application}`}>Document title</Label><Input id={`doc-title-${application}`} value={title} onChange={(e) => setTitle(e.target.value)} /></div>
      <div><Label htmlFor={`doc-file-${application}`}>File (maximum 25 MB)</Label><Input key={fileInputKey} id={`doc-file-${application}`} type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></div>
      <div className="self-end"><Button size="sm" disabled={!file || !title.trim() || upload.isPending} onClick={() => upload.mutate()}>Upload document</Button></div>
    </div> : null}
  </div>;
}
