"use client";

import { API_BASE_URL } from "@/services/client";

export type OwnSubmissionData = {
  id: number;
  answer: string;
  has_attachment: boolean;
  submitted_at: string;
};

export function OwnSubmission({ submission }: { submission: OwnSubmissionData }) {
  return <details className="mt-2 rounded-md border bg-background p-3 text-sm">
    <summary className="cursor-pointer font-medium">View your submission</summary>
    <p className="mt-2 text-xs text-muted-foreground">Submitted {new Date(submission.submitted_at).toLocaleString()}</p>
    {submission.answer && <p className="mt-2 whitespace-pre-wrap">{submission.answer}</p>}
    {submission.has_attachment && <a className="mt-2 inline-block text-primary underline print:hidden" href={`${API_BASE_URL}/homework/submission-files/${submission.id}/`}>Download your submitted file</a>}
  </details>;
}
