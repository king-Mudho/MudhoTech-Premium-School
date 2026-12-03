/**
 * A single headline figure.
 *
 * The number is the hero: large, tabular, and never recomputed here (money and
 * percentages arrive already formatted-ready from the API). An optional hint
 * explains where the figure came from without cluttering the tile.
 */

import type { LucideIcon } from "lucide-react";
import { Info } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

export type StatTone =
  | "default"
  | "primary"
  | "success"
  | "warning"
  | "destructive";

const toneChip: Record<StatTone, string> = {
  default: "bg-muted text-muted-foreground",
  primary: "bg-primary/10 text-primary",
  success: "bg-success/12 text-success",
  warning: "bg-warning/15 text-warning-foreground",
  destructive: "bg-destructive/10 text-destructive",
};

export function StatCard({
  label,
  value,
  sub,
  hint,
  icon: Icon,
  tone = "default",
  className,
}: {
  label: string;
  value: React.ReactNode;
  /** A short line under the value — a comparison, a share, a caveat. */
  sub?: React.ReactNode;
  /** Longer provenance text, shown on an info tooltip. */
  hint?: string;
  icon?: LucideIcon;
  tone?: StatTone;
  className?: string;
}) {
  return (
    <Card className={cn("h-full border-border/80 shadow-sm transition-shadow hover:shadow-md", className)}>
      <CardContent className="space-y-4 pt-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            {Icon ? (
              <span
                className={cn(
                  "grid size-10 shrink-0 place-items-center rounded-xl",
                  toneChip[tone]
                )}
              >
                <Icon className="size-4" aria-hidden />
              </span>
            ) : null}
            <p className="text-sm font-medium leading-snug text-muted-foreground">
              {label}
            </p>
          </div>
          {hint ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <button
                  type="button"
                  aria-label={`About ${label}`}
                  className="shrink-0 text-muted-foreground/50 transition-colors hover:text-muted-foreground"
                >
                  <Info className="size-3.5" aria-hidden />
                </button>
              </TooltipTrigger>
              <TooltipContent className="max-w-xs">{hint}</TooltipContent>
            </Tooltip>
          ) : null}
        </div>

        <p className="font-heading text-[1.8rem] font-semibold leading-none tracking-tight tabular-figures">
          {value}
        </p>
        {sub ? (
          <p className="text-xs leading-snug text-muted-foreground">{sub}</p>
        ) : null}
      </CardContent>
    </Card>
  );
}

export function StatGrid({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4",
        className
      )}
    >
      {children}
    </div>
  );
}
