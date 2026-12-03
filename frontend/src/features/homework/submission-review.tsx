"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api, API_BASE_URL } from "@/services/client";
import type { Paginated } from "@/types/api";

type Submission = { id: number; learner: string; answer: string; has_attachment: boolean; submitted_at: string };
export function SubmissionReview({ homeworkId }: { homeworkId: number }) {
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ["homework", "submissions", homeworkId, page], queryFn: () => api.get<Paginated<Submission>>(`/homework/homework/${homeworkId}/submissions/`, { params: { page } }), retry: false });
  return <Card className="lg:col-span-3"><CardHeader><CardTitle>Student submissions</CardTitle></CardHeader><CardContent>{query.isLoading ? <p className="text-sm">Loading submissions…</p> : query.isError ? <p className="text-sm text-muted-foreground">Submissions are available to the allocated subject teacher or an authorised administrator.</p> : !query.data?.results.length ? <p className="text-sm text-muted-foreground">No work submitted yet.</p> : <><ul className="space-y-3">{query.data.results.map((item) => <li key={item.id} className="rounded-lg border p-3 text-sm"><div className="flex flex-wrap justify-between gap-2"><strong>{item.learner}</strong><span className="text-muted-foreground">{new Date(item.submitted_at).toLocaleString()}</span></div>{item.answer && <p className="mt-2 whitespace-pre-wrap">{item.answer}</p>}{item.has_attachment && <a className="mt-2 inline-block text-primary underline" href={`${API_BASE_URL}/homework/submission-files/${item.id}/`}>Download submitted file</a>}</li>)}</ul><div className="mt-4 flex justify-between gap-2 text-sm"><span>Page {query.data.page} of {query.data.total_pages}</span><div className="flex gap-2"><Button size="sm" variant="outline" disabled={!query.data.previous} onClick={() => setPage((p) => p - 1)}>Previous</Button><Button size="sm" variant="outline" disabled={!query.data.next} onClick={() => setPage((p) => p + 1)}>Next</Button></div></div></>}</CardContent></Card>;
}
