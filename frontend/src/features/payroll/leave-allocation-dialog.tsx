"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { PermissionGate } from "@/components/shared/permission-gate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { payrollService } from "@/services/payroll";
import { staffService } from "@/services/staff";

export function LeaveAllocationDialog() {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [staff, setStaff] = useState<{ id: number; label: string } | null>(null);
  const [year, setYear] = useState("");
  const [typeId, setTypeId] = useState("");
  const [typeSearch, setTypeSearch] = useState("");
  const [days, setDays] = useState("");
  const queryClient = useQueryClient();
  const yearNumber = Number(year);
  const validYear = Number.isInteger(yearNumber) && yearNumber >= 1 && yearNumber <= 9999;
  const staffResults = useQuery({
    queryKey: ["payroll", "allocation-staff-search", search],
    queryFn: () => staffService.list({ search, is_active: true, page_size: 20 }),
    enabled: open && search.trim().length >= 2 && !staff,
  });
  const types = useQuery({ queryKey: ["payroll", "allocation-leave-types", typeSearch], queryFn: () => payrollService.listLeaveTypes({ is_active: true, search: typeSearch.trim() || undefined, page_size: 100 }), enabled: open });
  const selectedType = types.data?.results.find((row) => String(row.id) === typeId);
  const allocation = useQuery({
    queryKey: ["payroll", "allocation", staff?.id, yearNumber, typeId],
    queryFn: () => payrollService.listLeaveAllocations({ staff: staff!.id, year: yearNumber, leave_type: Number(typeId), page_size: 1 }),
    enabled: open && !!staff && validYear && !!typeId,
  });
  const balances = useQuery({
    queryKey: ["payroll", "leave-balances", staff?.id, yearNumber],
    queryFn: () => payrollService.leaveBalances(staff!.id, yearNumber),
    enabled: open && !!staff && validYear,
  });
  const current = allocation.data?.results[0];
  const balance = balances.data?.results.find((row) => row.leave_type === selectedType?.code);
  const save = useMutation({
    mutationFn: () => current
      ? payrollService.updateLeaveAllocation(current.id, days)
      : payrollService.createLeaveAllocation({ staff: staff!.id, leave_type: Number(typeId), year: yearNumber, days }),
    onSuccess: () => { toast.success("Individual entitlement saved."); setDays(""); void queryClient.invalidateQueries({ queryKey: ["payroll"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.fieldError("days") ?? error.fieldError("year") ?? error.fieldError("non_field_errors") ?? error.message : "Could not save the entitlement."),
  });
  const ready = !!staff && validYear && !!typeId && days !== "" && allocation.isSuccess && !allocation.isFetching && !save.isPending;

  return <Dialog open={open} onOpenChange={(next) => { if (next && !year) setYear(String(new Date().getFullYear())); setOpen(next); }}>
    <DialogTrigger asChild><Button variant="outline">Individual entitlements</Button></DialogTrigger>
    <DialogContent className="max-h-[90dvh] overflow-y-auto"><form method="post" className="space-y-4" onSubmit={(event) => { event.preventDefault(); if (ready) save.mutate(); }}>
      <DialogHeader><DialogTitle>Individual leave entitlement</DialogTitle><DialogDescription>Set an annual override for one employee and leave type. Approved leave cannot exceed the entitlement.</DialogDescription></DialogHeader>
      <div className="space-y-2"><Label htmlFor="allocation-person">Find staff member</Label><Input id="allocation-person" placeholder="Name or employee number" value={staff?.label ?? search} onChange={(event) => { setStaff(null); setSearch(event.target.value); setDays(""); }} />
        {!staff && search.trim().length >= 2 && <div className="max-h-36 overflow-y-auto rounded-md border text-sm">{staffResults.isFetching ? <p className="p-3">Searching…</p> : staffResults.isError ? <p className="p-3 text-destructive">Could not search staff.</p> : staffResults.data?.results.length ? staffResults.data.results.map((row) => <button type="button" key={row.id} className="block w-full px-3 py-2 text-left hover:bg-muted" onClick={() => setStaff({ id: row.id, label: `${row.full_name} · ${row.employee_id}` })}>{row.full_name} · {row.employee_id}</button>) : <p className="p-3 text-muted-foreground">No matching active staff.</p>}</div>}
      </div>
      <div className="grid gap-4 sm:grid-cols-2"><div className="space-y-2"><Label htmlFor="allocation-year">Calendar year</Label><Input id="allocation-year" type="number" min="1" max="9999" step="1" value={year} onChange={(event) => { setYear(event.target.value); setDays(""); }} required /></div><div className="space-y-2"><Label htmlFor="allocation-type-search">Find leave type</Label><Input id="allocation-type-search" placeholder="Name or code" value={typeSearch} onChange={(event) => { setTypeSearch(event.target.value); setTypeId(""); setDays(""); }} /><Label htmlFor="allocation-type">Leave type</Label><select id="allocation-type" className="w-full rounded-md border bg-background p-2 text-sm" value={typeId} onChange={(event) => { setTypeId(event.target.value); setDays(""); }} required><option value="">Choose a leave type</option>{types.data?.results.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select>{types.isError && <p className="text-xs text-destructive">Could not load leave types.</p>}{types.data && types.data.count > types.data.results.length && <p className="text-xs text-muted-foreground">More types exist; refine the search.</p>}</div></div>
      {staff && validYear && typeId && <div className="rounded-md border bg-muted/30 p-3 text-sm">{allocation.isFetching ? "Checking existing entitlement…" : allocation.isError ? <span className="text-destructive">Could not check the existing allocation.</span> : current ? `Individual entitlement: ${current.days} days.` : `No individual override. The default is ${selectedType?.default_days_per_year ?? "—"} days.`}{balance && <p className="mt-1 text-muted-foreground">Approved: {balance.taken} days · Remaining: {balance.remaining} days.</p>}{balances.isError && <p className="mt-1 text-destructive">Could not load the current balance.</p>}</div>}
      <div className="space-y-2"><Label htmlFor="allocation-days">Annual entitlement in days</Label><Input id="allocation-days" type="number" min="0" max="9999.99" step="0.01" value={days} onChange={(event) => setDays(event.target.value)} required /><p className="text-xs text-muted-foreground">Enter the total allowance for the year, not additional days.</p></div>
      <DialogFooter><Button type="button" variant="outline" onClick={() => setOpen(false)}>Close</Button>{current ? <PermissionGate module="payroll.leave_type" action="change"><Button type="submit" disabled={!ready}>Save entitlement</Button></PermissionGate> : <PermissionGate module="payroll.leave_type" action="add"><Button type="submit" disabled={!ready}>Set entitlement</Button></PermissionGate>}</DialogFooter>
    </form></DialogContent>
  </Dialog>;
}
