"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import type { Guardian } from "@/types/learners";

export function EditGuardian({ guardian }: { guardian: Guardian }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ first_name: guardian.first_name, last_name: guardian.last_name, phone: guardian.phone, email: guardian.email, address: guardian.address, occupation: guardian.occupation });
  const save = useMutation({ mutationFn: () => learnersService.updateGuardian(guardian.id, form), onSuccess: () => { toast.success("Guardian updated."); void client.invalidateQueries({ queryKey: ["learners"] }); setOpen(false); }, onError: (error) => { const details = error instanceof ApiError && error.details ? Object.values(error.details).flat().join(" ") : ""; toast.error(details || (error instanceof ApiError ? error.message : "Could not update guardian.")); } });
  if (!open) return <Button size="sm" variant="outline" onClick={() => setOpen(true)}>Edit</Button>;
  return <div className="space-y-2 min-w-56">
    {([["first_name", "First name"], ["last_name", "Surname"], ["phone", "Phone"], ["address", "Residential address"], ["email", "Email"], ["occupation", "Occupation"]] as const).map(([field, label]) => <div key={field}><Label htmlFor={`guardian-${guardian.id}-${field}`}>{label}</Label><Input id={`guardian-${guardian.id}-${field}`} type={field === "email" ? "email" : "text"} value={form[field]} onChange={(event) => setForm({ ...form, [field]: event.target.value })} /></div>)}
    <div className="flex gap-2"><Button size="sm" disabled={save.isPending || !form.first_name.trim() || !form.last_name.trim()} onClick={() => save.mutate()}>Save</Button><Button size="sm" variant="outline" onClick={() => setOpen(false)}>Cancel</Button></div>
  </div>;
}
