"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { learnersService } from "@/services/learners";

type Selection = { id: number; label: string };

export function MedicalLearnerSearch({ id, label, onChange }: {
  id: string;
  label: string;
  onChange: (id: string) => void;
}) {
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Selection | null>(null);
  const term = search.trim();
  const results = useQuery({
    queryKey: ["medical", "learner-search", term],
    queryFn: () => learnersService.list({ search: term, page_size: 20 }),
    enabled: term.length >= 2 && !selected,
  });

  return <div className="space-y-2">
    <Label htmlFor={id}>{label}</Label>
    <Input id={id} placeholder="Search name or admission number" value={selected?.label ?? search} onChange={(event) => {
      setSelected(null);
      setSearch(event.target.value);
      onChange("");
    }} autoComplete="off" />
    {!selected && term.length < 2 && <p className="text-xs text-muted-foreground">Enter at least two characters, then select a learner.</p>}
    {!selected && term.length >= 2 && <div className="max-h-48 overflow-y-auto rounded-md border text-sm" aria-live="polite">
      {results.isFetching ? <p className="p-3">Searching…</p>
        : results.isError ? <p className="p-3 text-destructive">Could not search learners. Check your access and try again.</p>
        : results.data?.results.length ? <>
          {results.data.results.map((learner) => <button type="button" key={learner.id} className="block w-full px-3 py-2 text-left hover:bg-muted" onClick={() => {
            setSelected({ id: learner.id, label: `${learner.full_name} · ${learner.admission_no}` });
            onChange(String(learner.id));
          }}>{learner.full_name} · {learner.admission_no}</button>)}
          {results.data.count > results.data.results.length && <p className="border-t p-3 text-xs text-muted-foreground">More matches exist. Refine the search to find the learner.</p>}
        </> : <p className="p-3 text-muted-foreground">No matching learners.</p>}
    </div>}
  </div>;
}
