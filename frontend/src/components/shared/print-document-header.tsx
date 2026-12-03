"use client";

import { useQuery } from "@tanstack/react-query";
import { settingsService } from "@/services/settings";

/** A consistent, ink-conscious heading for printed school records. */
export function PrintDocumentHeader({ title, number, eyebrow }: { title: string; number: string; eyebrow: string }) {
  const { data } = useQuery({ queryKey: ["settings", "current-context"], queryFn: settingsService.currentContext, staleTime: 5 * 60_000 });
  return (
    <header className="flex items-start justify-between gap-6 border-b-2 border-[#0466c1] pb-5">
      <div>
        {data?.school_name ? <p className="mb-2 text-sm font-bold text-slate-900">{data.school_name}</p> : null}
        <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-[#0466c1]">{eyebrow}</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight text-slate-950">{title}</h1>
      </div>
      <div className="text-right">
        <p className="text-[10px] font-bold uppercase tracking-widest text-slate-500">Reference</p>
        <p className="mt-1 text-sm font-semibold text-slate-900">{number}</p>
      </div>
    </header>
  );
}
