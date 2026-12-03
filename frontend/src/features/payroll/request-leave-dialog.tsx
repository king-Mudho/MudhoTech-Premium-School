"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/services/client";
import { payrollService } from "@/services/payroll";
import { staffService } from "@/services/staff";

export function RequestLeaveDialog({ onCreated }: { onCreated?: () => void }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [staff, setStaff] = useState<{ id: number; label: string } | null>(null);
  const [type, setType] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [days, setDays] = useState("");
  const [reason, setReason] = useState("");
  const queryClient = useQueryClient();
  const staffResults = useQuery({ queryKey: ["payroll", "leave-staff-search", search], queryFn: () => staffService.list({ search, is_active: true, page_size: 20 }), enabled: open && search.trim().length >= 2 && !staff });
  const types = useQuery({ queryKey: ["payroll", "leave-types", "active"], queryFn: () => payrollService.listLeaveTypes({ is_active: true, page_size: 100 }), enabled: open });
  const create = useMutation({
    mutationFn: () => payrollService.requestLeave({ staff: staff!.id, leave_type: Number(type), start_date: start, end_date: end, ...(days ? { days } : {}), reason: reason.trim() }),
    onSuccess: () => { toast.success("Leave request submitted for approval."); setOpen(false); setStaff(null); setSearch(""); setType(""); setStart(""); setEnd(""); setDays(""); setReason(""); onCreated?.(); void queryClient.invalidateQueries({ queryKey: ["payroll"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not submit the leave request."),
  });
  return <Dialog open={open} onOpenChange={setOpen}><DialogTrigger asChild><Button><Plus className="size-4" /> New leave request</Button></DialogTrigger><DialogContent className="max-h-[90dvh] overflow-y-auto">
    <form method="post" onSubmit={(event) => { event.preventDefault(); if (staff) create.mutate(); }} className="space-y-4"><DialogHeader><DialogTitle>New leave request</DialogTitle><DialogDescription>Record a request for an active staff member. Entitlement and overlapping dates are checked by the server.</DialogDescription></DialogHeader>
      <div className="space-y-2"><Label htmlFor="leave-person">Find staff member</Label><Input id="leave-person" placeholder="Name or employee number" value={staff?.label ?? search} onChange={(event) => { setStaff(null); setSearch(event.target.value); }} />{!staff && search.trim().length >= 2 && <div className="max-h-36 overflow-y-auto rounded-md border text-sm">{staffResults.isLoading ? <p className="p-3">Searching…</p> : staffResults.isError ? <p className="p-3 text-destructive">Could not search staff.</p> : staffResults.data?.results.length ? staffResults.data.results.map((row) => <button type="button" key={row.id} className="block w-full px-3 py-2 text-left hover:bg-muted" onClick={() => setStaff({ id: row.id, label: `${row.full_name} · ${row.employee_id}` })}>{row.full_name} · {row.employee_id}</button>) : <p className="p-3 text-muted-foreground">No matching active staff.</p>}</div>}</div>
      <div className="space-y-2"><Label htmlFor="leave-type">Leave type</Label><select id="leave-type" className="w-full rounded-md border bg-background p-2 text-sm" value={type} onChange={(event) => setType(event.target.value)} required><option value="">Choose a leave type</option>{types.data?.results.map((row) => <option key={row.id} value={row.id}>{row.name} {row.is_paid ? "(paid)" : "(unpaid)"}</option>)}</select>{types.isError ? <p className="text-xs text-destructive">Could not load leave types.</p> : types.data && !types.data.results.length ? <p className="text-xs text-muted-foreground">No active leave types are configured.</p> : null}</div>
      <div className="grid gap-4 sm:grid-cols-2"><div className="space-y-2"><Label htmlFor="leave-start">Start date</Label><Input id="leave-start" type="date" value={start} onChange={(event) => setStart(event.target.value)} required /></div><div className="space-y-2"><Label htmlFor="leave-end">End date</Label><Input id="leave-end" type="date" min={start || undefined} value={end} onChange={(event) => setEnd(event.target.value)} required /></div></div><p className="text-xs text-muted-foreground">For leave across a calendar year, submit a separate request for each year.</p>
      <div className="space-y-2"><Label htmlFor="leave-days">Days (optional)</Label><Input id="leave-days" type="number" min="0.5" step="0.01" value={days} onChange={(event) => setDays(event.target.value)} /><p className="text-xs text-muted-foreground">Leave blank to calculate weekdays, or enter a value such as 0.5 for a half-day.</p></div>
      <div className="space-y-2"><Label htmlFor="leave-reason">Reason (optional)</Label><Textarea id="leave-reason" maxLength={400} value={reason} onChange={(event) => setReason(event.target.value)} /></div>
      <DialogFooter><Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" disabled={create.isPending || !staff || !type || !start || !end}>{create.isPending ? "Submitting…" : "Submit request"}</Button></DialogFooter>
    </form></DialogContent></Dialog>;
}
