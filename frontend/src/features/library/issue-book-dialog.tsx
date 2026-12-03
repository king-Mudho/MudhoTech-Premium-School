"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { libraryService } from "@/services/library";

type Choice = { id: number; label: string };

export function IssueBookDialog({ onIssued }: { onIssued?: () => void }) {
  const [open, setOpen] = useState(false);
  const [bookSearch, setBookSearch] = useState("");
  const [memberSearch, setMemberSearch] = useState("");
  const [book, setBook] = useState<Choice | null>(null);
  const [member, setMember] = useState<Choice | null>(null);
  const [issuedOn, setIssuedOn] = useState("");
  const [dueOn, setDueOn] = useState("");
  const queryClient = useQueryClient();
  const books = useQuery({ queryKey: ["library", "issue-book-search", bookSearch], queryFn: () => libraryService.listBooks({ search: bookSearch, is_active: true, page_size: 20 }), enabled: open && bookSearch.trim().length >= 2 && !book });
  const members = useQuery({ queryKey: ["library", "issue-member-search", memberSearch], queryFn: () => libraryService.listMembers({ search: memberSearch, status: "active", page_size: 20 }), enabled: open && memberSearch.trim().length >= 2 && !member });
  const issue = useMutation({
    mutationFn: () => libraryService.issue({ book: book!.id, member: member!.id, ...(issuedOn ? { issued_on: issuedOn } : {}), ...(dueOn ? { due_on: dueOn } : {}) }),
    onSuccess: (loan) => { toast.success(`Book issued; due ${loan.due_on}.`); setOpen(false); setBook(null); setMember(null); setBookSearch(""); setMemberSearch(""); setIssuedOn(""); setDueOn(""); onIssued?.(); void queryClient.invalidateQueries({ queryKey: ["library"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not issue this book."),
  });
  return <Dialog open={open} onOpenChange={setOpen}><DialogTrigger asChild><Button><Plus className="size-4" /> Issue book</Button></DialogTrigger><DialogContent className="max-h-[90dvh] overflow-y-auto">
    <form method="post" onSubmit={(event) => { event.preventDefault(); if (book && member) issue.mutate(); }} className="space-y-4"><DialogHeader><DialogTitle>Issue a book</DialogTitle><DialogDescription>Choose an available title and an active library member.</DialogDescription></DialogHeader>
      <div className="space-y-2"><Label htmlFor="issue-book">Find a book</Label><Input id="issue-book" placeholder="Title or accession number" value={book?.label ?? bookSearch} onChange={(e) => { setBook(null); setBookSearch(e.target.value); }} />{!book && bookSearch.trim().length >= 2 && <div className="max-h-36 overflow-y-auto rounded-md border text-sm">{books.isLoading ? <p className="p-3">Searching…</p> : books.isError ? <p className="p-3 text-destructive">Could not search books.</p> : books.data?.results.length ? books.data.results.map((row) => <button type="button" key={row.id} disabled={row.copies_available < 1} className="block w-full px-3 py-2 text-left hover:bg-muted disabled:opacity-50" onClick={() => setBook({ id: row.id, label: `${row.title} · ${row.accession_no}` })}>{row.title} · {row.accession_no} · {row.copies_available} available</button>) : <p className="p-3 text-muted-foreground">No matching books.</p>}</div>}</div>
      <div className="space-y-2"><Label htmlFor="issue-member">Find a member</Label><Input id="issue-member" placeholder="Name or card number" value={member?.label ?? memberSearch} onChange={(e) => { setMember(null); setMemberSearch(e.target.value); }} />{!member && memberSearch.trim().length >= 2 && <div className="max-h-36 overflow-y-auto rounded-md border text-sm">{members.isLoading ? <p className="p-3">Searching…</p> : members.isError ? <p className="p-3 text-destructive">Could not search members.</p> : members.data?.results.length ? members.data.results.map((row) => <button type="button" key={row.id} className="block w-full px-3 py-2 text-left hover:bg-muted" onClick={() => setMember({ id: row.id, label: `${row.name} · ${row.card_no}` })}>{row.name} · {row.card_no}</button>) : <p className="p-3 text-muted-foreground">No matching active members.</p>}</div>}</div>
      <div className="grid gap-4 sm:grid-cols-2"><div className="space-y-2"><Label htmlFor="issue-date">Issue date (optional)</Label><Input id="issue-date" type="date" value={issuedOn} onChange={(e) => setIssuedOn(e.target.value)} /></div><div className="space-y-2"><Label htmlFor="issue-due">Due date (optional)</Label><Input id="issue-due" type="date" value={dueOn} onChange={(e) => setDueOn(e.target.value)} /></div></div><p className="text-xs text-muted-foreground">Leave dates blank to use today and the configured loan period.</p>
      <DialogFooter><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" disabled={issue.isPending || !book || !member}>{issue.isPending ? "Issuing…" : "Issue book"}</Button></DialogFooter>
    </form></DialogContent></Dialog>;
}
