"use client";

import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";

import { SvgImage } from "@/features/certificates/svg-image";
import { cn } from "@/lib/utils";
import { certificatesService } from "@/services/certificates";
import type { Audience, CatalogueDesign } from "@/types/certificates";

/**
 * Pick a print design by seeing it. Each tile is a SAMPLE rendering from the
 * server, so what is chosen is what will print. "Plain layout" keeps the
 * older text-only layout.
 */
export function DesignPicker({
  kind,
  value,
  onChange,
  audience,
  idPrefix,
}: {
  kind: "certificate" | "id_card";
  value: string;
  onChange: (key: string, design: CatalogueDesign | null) => void;
  /** ID card designs are made for learners or for staff. */
  audience?: Audience;
  idPrefix: string;
}) {
  const catalogue = useQuery({
    queryKey: ["certificates", "catalogue", kind],
    queryFn: () => certificatesService.catalogue(kind),
    staleTime: 5 * 60 * 1000,
  });

  const designs = (catalogue.data ?? []).filter(
    (design) => kind === "certificate" || !audience || design.audience === audience
  );

  if (catalogue.isLoading) {
    return (
      <div className="grid grid-cols-2 gap-2" aria-busy>
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className={cn("animate-pulse rounded-md bg-muted", kind === "certificate" ? "aspect-[297/210]" : "aspect-[856/539]")} />
        ))}
      </div>
    );
  }
  if (catalogue.isError) {
    return <p className="text-xs text-destructive">Could not load the print designs. The plain layout is still available.</p>;
  }

  const options: { key: string; design: CatalogueDesign | null }[] = [
    { key: "", design: null },
    ...designs.map((design) => ({ key: design.key, design })),
  ];

  return (
    <div role="radiogroup" aria-label="Print design" className="grid max-h-80 grid-cols-2 gap-2 overflow-y-auto pr-1">
      {options.map(({ key, design }) => {
        const selected = value === key;
        return (
          <button
            key={key || "plain"}
            id={`${idPrefix}-${key || "plain"}`}
            type="button"
            role="radio"
            aria-checked={selected}
            onClick={() => onChange(key, design)}
            className={cn(
              "group relative overflow-hidden rounded-md border bg-card text-left transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
              selected ? "border-primary ring-2 ring-primary/40" : "hover:border-foreground/30"
            )}
          >
            {design ? (
              <SvgImage svg={design.front} alt="" className="block w-full bg-white" />
            ) : (
              <div className={cn("flex items-center justify-center bg-muted/40 text-xs text-muted-foreground", kind === "certificate" ? "aspect-[297/210]" : "aspect-[856/539]")}>
                Plain layout
              </div>
            )}
            <span className="block truncate border-t px-2 py-1 text-[11px] font-medium">
              {design ? design.title : "Plain (text only)"}
            </span>
            {selected ? (
              <span className="absolute right-1 top-1 rounded-full bg-primary p-0.5 text-primary-foreground">
                <Check className="size-3" aria-hidden />
              </span>
            ) : null}
          </button>
        );
      })}
    </div>
  );
}
