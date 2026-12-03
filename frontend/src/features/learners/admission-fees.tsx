"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { MoneyDisplay } from "@/components/shared/money";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/providers/auth-provider";
import { billingService } from "@/services/billing";
import { ApiError } from "@/services/client";

export function AdmissionFees({ enrolment, term }: { enrolment: number; term: number }) {
  const { can } = useAuth();
  const client = useQueryClient();
  const [selected, setSelected] = useState("");
  const [dueOn, setDueOn] = useState("");
  const allowed = can("billing.invoice", "add") && can("billing.fee_structure", "view");
  const structures = useQuery({ queryKey: ["billing", "admission-structures", term], queryFn: () => billingService.listStructures({ term, is_active: true, page_size: 100 }), enabled: allowed });
  const choice = structures.data?.results.find((item) => String(item.id) === selected);
  const create = useMutation({ mutationFn: () => billingService.raiseForLearner({ enrolment, structure: Number(selected), due_on: dueOn || null }), onSuccess: (invoice) => { toast.success(`Invoice ${invoice.number} created.`); void client.invalidateQueries({ queryKey: ["billing"] }); setSelected(""); }, onError: (error) => { toast.error(error instanceof ApiError ? error.message : "Could not create invoice."); } });
  if (!allowed) return null;
  return <div className="space-y-2 border-t pt-3">
    <p className="font-semibold">Fees for this enrolment</p>
    <p>Select the correct fee structure to create an invoice. Charges are not created automatically.</p>
    <Label htmlFor={`fee-${enrolment}`}>Fee structure</Label>
    <select id={`fee-${enrolment}`} className="flex h-9 w-full rounded-md border border-input bg-background px-3 text-sm" value={selected} onChange={(e) => setSelected(e.target.value)}><option value="">Select a fee structure</option>{structures.data?.results.map((structure) => <option key={structure.id} value={structure.id}>{structure.name}{structure.class_level_name ? ` · ${structure.class_level_name}` : ""}</option>)}</select>
    {structures.isError ? <p>Could not load fee structures.</p> : null}
    {choice ? <div><p>Total (school base currency): <MoneyDisplay amount={choice.total} currency="" /></p>{choice.lines.map((line) => <p key={line.id}>{line.fee_type_name}: <MoneyDisplay amount={line.amount} currency="" /></p>)}</div> : null}
    <Label htmlFor={`fee-due-${enrolment}`}>Due date (optional)</Label><Input id={`fee-due-${enrolment}`} type="date" value={dueOn} onChange={(e) => setDueOn(e.target.value)} />
    <div className="flex flex-wrap gap-2"><Button size="sm" disabled={!choice || create.isPending} onClick={() => create.mutate()}>Create invoice</Button><Link className="self-center underline" href="/billing/invoices">View invoices</Link></div>
  </div>;
}
