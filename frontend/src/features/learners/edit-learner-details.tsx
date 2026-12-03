"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import type { LearnerDetail } from "@/types/learners";

export function EditLearnerDetails({ learner }: { learner: LearnerDetail }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ first_name: learner.first_name, middle_name: learner.middle_name, last_name: learner.last_name, date_of_birth: learner.date_of_birth ?? "", nationality: learner.nationality, country_of_birth: learner.country_of_birth, place_of_birth: learner.place_of_birth, home_language: learner.home_language, other_languages: learner.other_languages, current_address: learner.current_address, previous_school: learner.previous_school, email: learner.email, phone: learner.phone });
  const save = useMutation({ mutationFn: () => learnersService.update(learner.id, form), onSuccess: () => { toast.success("Learner details updated."); void client.invalidateQueries({ queryKey: ["learners"] }); setOpen(false); }, onError: (error) => { const details = error instanceof ApiError && error.details ? Object.values(error.details).flat().join(" ") : ""; toast.error(details || (error instanceof ApiError ? error.message : "Could not update learner.")); } });
  if (!open) return <Button size="sm" variant="outline" onClick={() => setOpen(true)}>Edit details</Button>;
  return <div className="mt-4 grid gap-3 sm:grid-cols-2">
    {([["first_name", "First name *"], ["middle_name", "Middle name"], ["last_name", "Surname *"], ["date_of_birth", "Date of birth *"], ["nationality", "Nationality *"], ["country_of_birth", "Country of birth"], ["place_of_birth", "Place of birth"], ["home_language", "Home language"], ["other_languages", "Other languages"], ["current_address", "Residential address"], ["previous_school", "Previous school"], ["phone", "Phone"], ["email", "Email"]] as const).map(([field, label]) => <div key={field}><Label htmlFor={`edit-${field}`}>{label}</Label><Input id={`edit-${field}`} type={field === "date_of_birth" ? "date" : field === "email" ? "email" : "text"} value={form[field]} onChange={(event) => setForm({ ...form, [field]: event.target.value })} /></div>)}
    <div className="flex gap-2 sm:col-span-2"><Button size="sm" disabled={save.isPending || !form.first_name.trim() || !form.last_name.trim() || !form.date_of_birth || !form.nationality.trim()} onClick={() => save.mutate()}>Save changes</Button><Button size="sm" variant="outline" onClick={() => setOpen(false)}>Cancel</Button></div>
  </div>;
}
