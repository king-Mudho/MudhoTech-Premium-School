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
import { learnersService } from "@/services/learners";
import { libraryService } from "@/services/library";
import { staffService } from "@/services/staff";

function localToday() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function AddMemberDialog() {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<"learner" | "staff">("learner");
  const [search, setSearch] = useState("");
  const [person, setPerson] = useState<{ id: number; label: string } | null>(null);
  const [card, setCard] = useState("");
  const [joined, setJoined] = useState("");
  const [limit, setLimit] = useState("3");
  const queryClient = useQueryClient();
  const learners = useQuery({ queryKey: ["library", "member-search", "learner", search], queryFn: () => learnersService.list({ search, is_active: true, page_size: 20 }), enabled: open && kind === "learner" && search.trim().length >= 2 && !person });
  const staff = useQuery({ queryKey: ["library", "member-search", "staff", search], queryFn: () => staffService.list({ search, is_active: true, page_size: 20 }), enabled: open && kind === "staff" && search.trim().length >= 2 && !person });
  const results = kind === "learner" ? learners.data?.results.map((row) => ({ id: row.id, label: `${row.full_name} · ${row.admission_no}` })) : staff.data?.results.map((row) => ({ id: row.id, label: `${row.full_name} · ${row.employee_id}` }));
  const lookup = kind === "learner" ? learners : staff;
  const create = useMutation({
    mutationFn: () => libraryService.createMember({ card_no: card.trim(), joined_on: joined, borrowing_limit: Number(limit), ...(kind === "learner" ? { learner: person!.id } : { staff: person!.id }) }),
    onSuccess: () => { toast.success("Library member registered."); setOpen(false); setPerson(null); setSearch(""); setCard(""); setLimit("3"); setJoined(""); void queryClient.invalidateQueries({ queryKey: ["library"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not register the member."),
  });
  return <Dialog open={open} onOpenChange={(next) => { if (next && !joined) setJoined(localToday()); setOpen(next); }}><DialogTrigger asChild><Button><Plus className="size-4" /> Register member</Button></DialogTrigger><DialogContent className="max-h-[90dvh] overflow-y-auto">
    <form method="post" onSubmit={(event) => { event.preventDefault(); if (person) create.mutate(); }} className="space-y-4"><DialogHeader><DialogTitle>Register a library member</DialogTitle><DialogDescription>Link the card to an existing learner or staff record.</DialogDescription></DialogHeader>
      <div className="space-y-2"><Label htmlFor="member-kind">Member type</Label><select id="member-kind" className="w-full rounded-md border bg-background p-2 text-sm" value={kind} onChange={(e) => { setKind(e.target.value as "learner" | "staff"); setPerson(null); setSearch(""); }}><option value="learner">Learner</option><option value="staff">Staff</option></select></div>
      <div className="space-y-2"><Label htmlFor="member-person">Find {kind}</Label><Input id="member-person" placeholder="Name or identification number" value={person?.label ?? search} onChange={(e) => { setPerson(null); setSearch(e.target.value); }} />{!person && search.trim().length >= 2 && <div className="max-h-36 overflow-y-auto rounded-md border text-sm">{lookup.isLoading ? <p className="p-3">Searching…</p> : lookup.isError ? <p className="p-3 text-destructive">Search failed. Check your access and try again.</p> : results?.length ? results.map((row) => <button type="button" key={row.id} className="block w-full px-3 py-2 text-left hover:bg-muted" onClick={() => setPerson(row)}>{row.label}</button>) : <p className="p-3 text-muted-foreground">No matches found.</p>}</div>}</div>
      <div className="grid gap-4 sm:grid-cols-3"><div className="space-y-2"><Label htmlFor="member-card">Card number</Label><Input id="member-card" value={card} onChange={(e) => setCard(e.target.value)} maxLength={50} required /></div><div className="space-y-2"><Label htmlFor="member-joined">Joined on</Label><Input id="member-joined" type="date" value={joined} onChange={(e) => setJoined(e.target.value)} required /></div><div className="space-y-2"><Label htmlFor="member-limit">Borrowing limit</Label><Input id="member-limit" type="number" min={1} max={32767} step={1} value={limit} onChange={(e) => setLimit(e.target.value)} required /></div></div>
      <DialogFooter><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" disabled={create.isPending || !person || !card.trim() || !joined || !limit}>{create.isPending ? "Saving…" : "Register member"}</Button></DialogFooter>
    </form></DialogContent></Dialog>;
}
