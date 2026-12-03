"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { payrollService } from "@/services/payroll";

export function LeaveTypesDialog() {
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [days, setDays] = useState("0");
  const [paid, setPaid] = useState(true);
  const queryClient = useQueryClient();
  const types = useQuery({ queryKey: ["payroll", "leave-types", "all"], queryFn: () => payrollService.listLeaveTypes({ page_size: 100 }), enabled: open });
  const create = useMutation({
    mutationFn: () => payrollService.createLeaveType({ code: code.trim().toUpperCase(), name: name.trim(), is_paid: paid, default_days_per_year: days }),
    onSuccess: () => { toast.success("Leave type added."); setCode(""); setName(""); setDays("0"); setPaid(true); void queryClient.invalidateQueries({ queryKey: ["payroll", "leave-types"] }); },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not add the leave type."),
  });
  return <Dialog open={open} onOpenChange={setOpen}><DialogTrigger asChild><Button variant="outline">Leave types</Button></DialogTrigger><DialogContent className="max-h-[90dvh] overflow-y-auto"><DialogHeader><DialogTitle>Leave types</DialogTitle><DialogDescription>Set the default annual entitlement and whether each type is paid.</DialogDescription></DialogHeader>
    {types.isLoading ? <p className="text-sm">Loading leave types…</p> : types.isError ? <p className="text-sm text-destructive">Could not load leave types.</p> : types.data?.results.length ? <ul className="divide-y rounded-md border">{types.data.results.map((row) => <li key={row.id} className="flex flex-wrap justify-between gap-2 p-3 text-sm"><span><strong>{row.name}</strong> · {row.code}{row.is_active ? "" : " · inactive"}</span><span>{row.default_days_per_year} days · {row.is_paid ? "paid" : "unpaid"}</span></li>)}</ul> : <p className="text-sm text-muted-foreground">No leave types are configured.</p>}
    <form method="post" onSubmit={(event) => { event.preventDefault(); create.mutate(); }} className="space-y-4 border-t pt-4"><h3 className="font-semibold">Add a leave type</h3><div className="grid gap-4 sm:grid-cols-2"><div className="space-y-2"><Label htmlFor="leave-code">Code</Label><Input id="leave-code" maxLength={32} value={code} onChange={(event) => setCode(event.target.value)} required /></div><div className="space-y-2"><Label htmlFor="leave-name">Name</Label><Input id="leave-name" maxLength={100} value={name} onChange={(event) => setName(event.target.value)} required /></div><div className="space-y-2"><Label htmlFor="leave-entitlement">Default days per year</Label><Input id="leave-entitlement" type="number" min="0" max="9999.99" step="0.01" value={days} onChange={(event) => setDays(event.target.value)} required /></div><label className="flex items-center gap-2 self-end pb-2 text-sm"><Checkbox checked={paid} onCheckedChange={(value) => setPaid(value === true)} /> Paid leave</label></div><DialogFooter><Button type="submit" disabled={create.isPending || !code.trim() || !name.trim() || days === ""}>{create.isPending ? "Saving…" : "Add leave type"}</Button></DialogFooter></form>
  </DialogContent></Dialog>;
}
