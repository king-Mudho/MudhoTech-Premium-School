"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/services/client";
import { learnersService } from "@/services/learners";
import type { AdmissionApplication } from "@/types/learners";

type Contact = AdmissionApplication["emergency_contacts"][number];
const emptyContact = (): Contact => ({ full_name: "", relationship: "", phone: "", alternative_phone: "", address: "", priority: 1, authorised_to_collect: false });

export function EditAdmissionContacts({ application }: { application: AdmissionApplication }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [expectedRevision, setExpectedRevision] = useState(application.revision);
  const save = useMutation({
    mutationFn: () => learnersService.updateApplication(application.id, { emergency_contacts: contacts.map((contact, index) => ({ ...contact, priority: index + 1 })), expected_revision: expectedRevision }),
    onSuccess: () => { toast.success("Emergency contacts updated."); void client.invalidateQueries({ queryKey: ["learners"] }); setOpen(false); },
    onError: (error) => { if (error instanceof ApiError && error.code === "stale_application") void client.invalidateQueries({ queryKey: ["learners", "applications"] }); const details = error instanceof ApiError && error.details ? Object.values(error.details).flat().join(" ") : ""; toast.error(details || (error instanceof ApiError ? error.message : "Could not update contacts.")); },
  });
  if (!open) return <Button size="sm" variant="outline" onClick={() => { setContacts(application.emergency_contacts.map((contact) => ({ ...contact }))); setExpectedRevision(application.revision); setOpen(true); }}>Edit emergency contacts</Button>;
  const valid = contacts.length > 0 && contacts.every((contact) => contact.full_name.trim() && contact.relationship.trim() && contact.phone.trim());
  return <div className="space-y-3 rounded-md border p-3"><p>Contacts are prioritised in the order shown.</p>{contacts.map((contact, index) => <div key={index} className="grid gap-2 rounded-md border p-3 sm:grid-cols-2">
    <p className="font-medium sm:col-span-2">Contact {index + 1}</p>
    {([["full_name", "Full name *"], ["relationship", "Relationship *"], ["phone", "Phone *"], ["alternative_phone", "Alternative phone"], ["address", "Residential address"]] as const).map(([field, label]) => <div key={field}><Label htmlFor={`contact-${application.id}-${index}-${field}`}>{label}</Label><Input id={`contact-${application.id}-${index}-${field}`} value={contact[field]} onChange={(event) => setContacts((current) => current.map((item, position) => position === index ? { ...item, [field]: event.target.value } : item))} /></div>)}
    <label className="flex items-center gap-2"><input type="checkbox" checked={contact.authorised_to_collect} onChange={(event) => setContacts((current) => current.map((item, position) => position === index ? { ...item, authorised_to_collect: event.target.checked } : item))} /> Authorised to collect learner</label>
    <Button type="button" size="sm" variant="outline" onClick={() => setContacts((current) => current.filter((_, position) => position !== index))}>Remove contact</Button>
  </div>)}<div className="flex flex-wrap gap-2"><Button type="button" size="sm" variant="outline" onClick={() => setContacts((current) => [...current, emptyContact()])}>Add contact</Button><Button type="button" size="sm" disabled={!valid || save.isPending} onClick={() => save.mutate()}>Save contacts</Button><Button type="button" size="sm" variant="outline" onClick={() => setOpen(false)}>Cancel</Button></div></div>;
}
