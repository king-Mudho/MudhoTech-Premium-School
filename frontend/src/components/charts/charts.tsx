"use client";

/**
 * Charts, drawn in plain SVG so they follow the theme tokens and need no
 * chart library.
 *
 * Fixed specs (see the data-viz method): 2px lines, area washes at ~10%,
 * bars no thicker than 24px with a 4px rounded data end and a square base,
 * a 2px surface gap between touching segments, end dots of r=4 with a 2px
 * surface ring, hairline gridlines, and text in text colours, never in the
 * series colour. Every chart has a hover/focus readout and a table view, so
 * no value depends on colour or on hovering.
 */

import { useEffect, useId, useRef, useState } from "react";
import type { KeyboardEvent, ReactNode } from "react";

import { formatDecimal } from "@/lib/format-decimal.mjs";
import { cn } from "@/lib/utils";

export type Unit = "count" | "percent" | "money";

/** Categorical slots, in fixed order. Never cycled: past four, fold to "Other". */
export const SERIES_COLORS = ["var(--viz-1)", "var(--viz-2)", "var(--viz-3)", "var(--viz-4)"];
/** One hue, light to dark, for ordered parts (score bands, stages). */
export const ORDINAL_COLORS = ["var(--viz-ord-1)", "var(--viz-ord-2)", "var(--viz-ord-3)", "var(--viz-ord-4)"];

export function formatValue(value: number | string | null | undefined, unit: Unit): string {
  if (value === null || value === undefined || value === "") return "No data";
  // Plotted money is a number; the API's exact strings are kept where given.
  if (unit === "money") return formatDecimal(typeof value === "number" ? value.toFixed(2) : value);
  const n = Number(value);
  if (!Number.isFinite(n)) return "No data";
  if (unit === "percent") return `${n.toFixed(1)}%`;
  return n.toLocaleString();
}

/** Axis ticks: compact once the axis reaches ten thousand. */
function formatTick(n: number, unit: Unit, max: number): string {
  if (unit === "percent") return `${Math.round(n)}%`;
  if (max >= 10_000) {
    if (n >= 1_000_000) return `${+(n / 1_000_000).toFixed(1)}M`;
    if (n >= 1_000) return `${+(n / 1_000).toFixed(1)}K`;
  }
  return Math.round(n).toLocaleString();
}

/** A clean step: 1, 2, 2.5 or 5 times a power of ten. */
function niceStep(raw: number): number {
  if (raw <= 0) return 1;
  const exp = Math.pow(10, Math.floor(Math.log10(raw)));
  const f = raw / exp;
  return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * exp;
}

/** Top of the axis: four clean steps that reach the largest value. */
function niceMax(max: number, unit: Unit): number {
  if (unit === "percent" && max <= 100) return 100;
  // Counts step in whole numbers, so a small axis reads 0, 1, 2, 3, 4.
  const step = niceStep(max / 4);
  return (unit === "count" ? Math.max(1, Math.ceil(step)) : step) * 4;
}

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

// ------------------------------------------------------------------ pieces

export function Legend({ items, shape = "rect" }: { items: { label: string; color: string }[]; shape?: "rect" | "line" }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          {shape === "line" ? (
            <span aria-hidden className="h-0.5 w-3.5 rounded-full" style={{ background: item.color }} />
          ) : (
            <span aria-hidden className="size-2.5 rounded-[3px]" style={{ background: item.color }} />
          )}
          {item.label}
        </li>
      ))}
    </ul>
  );
}

type TooltipRow = { label: string; value: string; color?: string };
type TooltipState = { x: number; y: number; title: string; rows: TooltipRow[] } | null;

function Tooltip({ state, width }: { state: TooltipState; width: number }) {
  if (!state) return null;
  const left = Math.min(Math.max(state.x, 70), Math.max(70, width - 70));
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 min-w-32 -translate-x-1/2 -translate-y-full rounded-lg border bg-popover px-3 py-2 text-xs shadow-md"
      style={{ left, top: state.y - 8 }}
    >
      <p className="mb-1 text-muted-foreground">{state.title}</p>
      {state.rows.map((row) => (
        <p key={row.label} className="flex items-center gap-2">
          {row.color ? <span aria-hidden className="h-0.5 w-3 rounded-full" style={{ background: row.color }} /> : null}
          <span className="font-semibold tabular-nums text-foreground">{row.value}</span>
          <span className="text-muted-foreground">{row.label}</span>
        </p>
      ))}
    </div>
  );
}

/** The table view every chart carries, so nothing is reachable only by hover. */
export function ChartTable({ caption, columns, rows }: { caption: string; columns: string[]; rows: (string | number)[][] }) {
  return (
    <details className="mt-3 text-xs">
      <summary className="cursor-pointer select-none text-muted-foreground hover:text-foreground">Show as table</summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full border-collapse">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b text-left text-muted-foreground">
              {columns.map((c, i) => (
                <th key={c} scope="col" className={cn("py-1.5 pr-3 font-medium", i > 0 && "text-right")}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, r) => (
              <tr key={r} className="border-b border-border/60 last:border-0">
                {row.map((cell, i) =>
                  i === 0 ? (
                    <th key={i} scope="row" className="py-1.5 pr-3 text-left font-normal">{cell}</th>
                  ) : (
                    <td key={i} className="py-1.5 pr-3 text-right tabular-nums">{cell}</td>
                  )
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function ChartEmpty({ children }: { children: ReactNode }) {
  return <p className="grid h-40 place-items-center rounded-xl bg-muted/30 px-4 text-center text-sm text-muted-foreground">{children}</p>;
}

// ------------------------------------------------------------------ trend

export type TrendSeries = { key: string; label: string; color: string };
export type TrendPointValues = { label: string; values: Record<string, number | null> };

/**
 * Change over time. One series draws a line over a 10% wash; two or more
 * draw lines only, with a legend. A month with no value breaks the line
 * rather than dropping to zero.
 */
export function TrendChart({
  points,
  series,
  unit,
  height = 200,
  title,
}: {
  points: TrendPointValues[];
  series: TrendSeries[];
  unit: Unit;
  height?: number;
  title: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const pad = { top: 12, right: 16, bottom: 26, left: 44 };
  const plotW = Math.max(0, width - pad.left - pad.right);
  const plotH = height - pad.top - pad.bottom;
  const all = points.flatMap((p) => series.map((s) => p.values[s.key])).filter((v): v is number => v !== null && Number.isFinite(v));
  const max = niceMax(Math.max(0, ...all), unit);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  const x = (i: number) => pad.left + (points.length <= 1 ? plotW / 2 : (i / (points.length - 1)) * plotW);
  const y = (v: number) => pad.top + plotH - (v / max) * plotH;
  const single = series.length === 1;
  const labelEvery = Math.max(1, Math.ceil(points.length / Math.max(1, Math.floor(plotW / 56))));

  function segments(key: string) {
    const out: { i: number; v: number }[][] = [];
    let run: { i: number; v: number }[] = [];
    points.forEach((p, i) => {
      const v = p.values[key];
      if (v === null || v === undefined || !Number.isFinite(v)) {
        if (run.length) out.push(run);
        run = [];
      } else run.push({ i, v });
    });
    if (run.length) out.push(run);
    return out;
  }

  function pick(clientX: number) {
    const box = ref.current?.getBoundingClientRect();
    if (!box || !points.length) return;
    const rel = clientX - box.left - pad.left;
    const i = points.length <= 1 ? 0 : Math.round((rel / plotW) * (points.length - 1));
    setActive(Math.max(0, Math.min(points.length - 1, i)));
  }

  function onKey(e: KeyboardEvent) {
    if (!points.length) return;
    if (e.key === "ArrowRight") setActive((a) => Math.min(points.length - 1, (a ?? -1) + 1));
    else if (e.key === "ArrowLeft") setActive((a) => Math.max(0, (a ?? points.length) - 1));
    else if (e.key === "Escape") setActive(null);
    else return;
    e.preventDefault();
  }

  const tip: TooltipState =
    active === null || !points[active]
      ? null
      : {
          x: x(active),
          y: Math.min(...series.map((s) => (points[active].values[s.key] ?? null) === null ? pad.top + plotH : y(points[active].values[s.key] as number))),
          title: points[active].label,
          rows: series.map((s) => ({ label: s.label, value: formatValue(points[active].values[s.key], unit), color: s.color })),
        };

  return (
    <div>
      {!single ? <div className="mb-2"><Legend items={series} shape="line" /></div> : null}
      <div ref={ref} className="relative">
        {width > 0 ? (
          <svg
            width={width}
            height={height}
            role="img"
            aria-label={`${title}. Use the left and right arrow keys to read each month.`}
            tabIndex={0}
            onKeyDown={onKey}
            onBlur={() => setActive(null)}
            onPointerMove={(e) => pick(e.clientX)}
            onPointerLeave={() => setActive(null)}
            className="block touch-pan-y rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {ticks.map((t) => (
              <g key={t}>
                <line x1={pad.left} x2={pad.left + plotW} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--viz-axis)" : "var(--viz-grid)"} strokeWidth={1} />
                <text x={pad.left - 8} y={y(t)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[10px] tabular-nums">{formatTick(t, unit, max)}</text>
              </g>
            ))}
            {points.map((p, i) =>
              i % labelEvery === 0 ? (
                <text key={p.label} x={x(i)} y={height - 8} textAnchor="middle" className="fill-muted-foreground text-[10px]">{p.label}</text>
              ) : null
            )}
            {active !== null ? <line x1={x(active)} x2={x(active)} y1={pad.top} y2={pad.top + plotH} stroke="var(--viz-axis)" strokeWidth={1} /> : null}
            {series.map((s) =>
              segments(s.key).map((run, r) => {
                const d = run.map((pt, k) => `${k ? "L" : "M"}${x(pt.i)},${y(pt.v)}`).join("");
                const area = `${d}L${x(run[run.length - 1].i)},${y(0)}L${x(run[0].i)},${y(0)}Z`;
                return (
                  <g key={`${s.key}-${r}`}>
                    {single ? <path d={area} fill={s.color} opacity={0.1} /> : null}
                    <path d={d} fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
                    {run.length === 1 ? <circle cx={x(run[0].i)} cy={y(run[0].v)} r={4} fill={s.color} stroke="var(--viz-surface)" strokeWidth={2} /> : null}
                  </g>
                );
              })
            )}
            {series.map((s) => {
              const i = active ?? (() => {
                for (let k = points.length - 1; k >= 0; k--) if (points[k].values[s.key] !== null && points[k].values[s.key] !== undefined) return k;
                return -1;
              })();
              const v = i >= 0 ? points[i]?.values[s.key] : null;
              if (v === null || v === undefined) return null;
              return <circle key={s.key} cx={x(i)} cy={y(v)} r={4} fill={s.color} stroke="var(--viz-surface)" strokeWidth={2} />;
            })}
          </svg>
        ) : (
          <div style={{ height }} />
        )}
        <Tooltip state={tip} width={width} />
      </div>
      <ChartTable
        caption={title}
        columns={["Month", ...series.map((s) => s.label)]}
        rows={points.map((p) => [p.label, ...series.map((s) => formatValue(p.values[s.key], unit))])}
      />
    </div>
  );
}

// ------------------------------------------------------------------ bars

export type BarRow = { id: string | number | null; label: string; value: number | null; detail?: string };

/**
 * Comparing groups. Horizontal bars, so long class names stay readable; the
 * value sits at the tip in text colour. With `onSelect` each row is a button
 * that drills down a level.
 */
export function BarList({
  rows,
  unit,
  title,
  color = "var(--viz-1)",
  onSelect,
  selectHint,
}: {
  rows: BarRow[];
  unit: Unit;
  title: string;
  color?: string;
  onSelect?: (row: BarRow) => void;
  selectHint?: string;
}) {
  const values = rows.map((r) => r.value).filter((v): v is number => v !== null && Number.isFinite(v));
  const max = unit === "percent" ? Math.max(100, ...values) : Math.max(0, ...values) || 1;
  const id = useId();

  return (
    <div>
      <ul aria-labelledby={id} className="space-y-1">
        <li id={id} className="sr-only">{title}</li>
        {rows.map((row) => {
          const pct = row.value === null ? 0 : Math.max(0, (row.value / max) * 100);
          const content = (
            <>
              <span className="w-24 shrink-0 truncate text-left text-xs text-muted-foreground sm:w-32" title={row.label}>{row.label}</span>
              <span className="relative flex h-5 flex-1 items-center">
                {row.value === null ? (
                  <span className="text-[11px] italic text-muted-foreground">No data</span>
                ) : (
                  <>
                    <span
                      aria-hidden
                      className="h-4 rounded-r-[4px] transition-[width] duration-500 group-hover:brightness-110"
                      style={{ width: `${pct}%`, minWidth: row.value > 0 ? 3 : 0, background: color }}
                    />
                    <span className="ml-2 shrink-0 text-xs font-medium tabular-nums text-foreground">{formatValue(row.value, unit)}</span>
                  </>
                )}
              </span>
            </>
          );
          const label = `${row.label}: ${formatValue(row.value, unit)}${row.detail ? `, ${row.detail}` : ""}`;
          return (
            <li key={`${row.id}-${row.label}`}>
              {onSelect ? (
                <button
                  type="button"
                  onClick={() => onSelect(row)}
                  aria-label={`${label}. ${selectHint ?? "Open"}`}
                  title={row.detail ? `${label}` : undefined}
                  className="group flex w-full items-center gap-3 rounded-md px-1.5 py-1 hover:bg-accent/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {content}
                </button>
              ) : (
                <div className="group flex items-center gap-3 px-1.5 py-1" title={row.detail ? label : undefined} aria-label={label} role="group">
                  {content}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <ChartTable
        caption={title}
        columns={["Group", "Value", ...(rows.some((r) => r.detail) ? ["Detail"] : [])]}
        rows={rows.map((r) => [r.label, formatValue(r.value, unit), ...(rows.some((x) => x.detail) ? [r.detail ?? ""] : [])])}
      />
    </div>
  );
}

// ------------------------------------------------------------------ stacked columns

export type StackPart = { key: string; label: string; color: string };
export type StackGroup = { label: string; values: Record<string, number> };

/** Parts of each group, side by side: e.g. girls and boys in each grade. */
export function StackedColumns({
  groups,
  parts,
  title,
  height = 200,
}: {
  groups: StackGroup[];
  parts: StackPart[];
  title: string;
  height?: number;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<TooltipState>(null);
  const pad = { top: 12, right: 8, bottom: 26, left: 40 };
  const plotW = Math.max(0, width - pad.left - pad.right);
  const plotH = height - pad.top - pad.bottom;
  const totals = groups.map((g) => parts.reduce((sum, p) => sum + (g.values[p.key] ?? 0), 0));
  const max = niceMax(Math.max(0, ...totals), "count");
  const band = groups.length ? plotW / groups.length : 0;
  const barW = Math.min(24, Math.max(6, band * 0.5));
  const y = (v: number) => pad.top + plotH - (v / max) * plotH;
  const ticks = [0, 0.5, 1].map((f) => f * max);

  return (
    <div>
      <div className="mb-2"><Legend items={parts} /></div>
      <div ref={ref} className="relative" onPointerLeave={() => setTip(null)}>
        {width > 0 ? (
          <svg width={width} height={height} role="img" aria-label={title} className="block">
            {ticks.map((t) => (
              <g key={t}>
                <line x1={pad.left} x2={pad.left + plotW} y1={y(t)} y2={y(t)} stroke={t === 0 ? "var(--viz-axis)" : "var(--viz-grid)"} />
                <text x={pad.left - 8} y={y(t)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[10px] tabular-nums">{formatTick(t, "count", max)}</text>
              </g>
            ))}
            {groups.map((g, gi) => {
              const cx = pad.left + band * gi + band / 2;
              let base = 0;
              const visible = parts.filter((p) => (g.values[p.key] ?? 0) > 0);
              return (
                <g key={g.label}>
                  {visible.map((p, k) => {
                    const v = g.values[p.key] ?? 0;
                    const top = y(base + v);
                    const bottom = y(base);
                    base += v;
                    const isTop = k === visible.length - 1;
                    // 2px surface gap between segments; only the top segment rounds.
                    const h = Math.max(1, bottom - top - (k > 0 ? 2 : 0));
                    const yTop = top;
                    const r = isTop ? Math.min(4, h) : 0;
                    const d = `M${cx - barW / 2},${yTop + h}V${yTop + r}Q${cx - barW / 2},${yTop} ${cx - barW / 2 + r},${yTop}H${cx + barW / 2 - r}Q${cx + barW / 2},${yTop} ${cx + barW / 2},${yTop + r}V${yTop + h}Z`;
                    return (
                      <path
                        key={p.key}
                        d={d}
                        fill={p.color}
                        tabIndex={0}
                        aria-label={`${g.label}, ${p.label}: ${v.toLocaleString()}`}
                        className="outline-none hover:brightness-110 focus-visible:brightness-110"
                        onPointerMove={() => setTip({ x: cx, y: yTop, title: g.label, rows: parts.map((q) => ({ label: q.label, value: (g.values[q.key] ?? 0).toLocaleString(), color: q.color })) })}
                        onFocus={() => setTip({ x: cx, y: yTop, title: g.label, rows: parts.map((q) => ({ label: q.label, value: (g.values[q.key] ?? 0).toLocaleString(), color: q.color })) })}
                        onBlur={() => setTip(null)}
                      />
                    );
                  })}
                  <text x={cx} y={height - 8} textAnchor="middle" className="fill-muted-foreground text-[10px]">
                    {g.label.length > Math.max(4, Math.floor(band / 6.5)) ? `${g.label.slice(0, Math.max(3, Math.floor(band / 6.5) - 1))}…` : g.label}
                  </text>
                </g>
              );
            })}
          </svg>
        ) : (
          <div style={{ height }} />
        )}
        <Tooltip state={tip} width={width} />
      </div>
      <ChartTable
        caption={title}
        columns={["Group", ...parts.map((p) => p.label), "Total"]}
        rows={groups.map((g, i) => [g.label, ...parts.map((p) => (g.values[p.key] ?? 0).toLocaleString()), totals[i].toLocaleString()])}
      />
    </div>
  );
}

// ------------------------------------------------------------------ segmented bar

export type Segment = { key: string; label: string; value: number };

/**
 * One whole, split into parts: a tall (28px) segmented bar. A part prints its
 * share inside only when the text fits; otherwise the legend, the hover
 * readout and the table carry it.
 */
export function SegmentedBar({
  segments,
  title,
  colors = SERIES_COLORS,
  unit = "count",
}: {
  segments: Segment[];
  title: string;
  colors?: string[];
  unit?: Unit;
}) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [tip, setTip] = useState<TooltipState>(null);
  // Never more than four colours: the rest fold into "Other".
  const folded: Segment[] =
    segments.length > colors.length
      ? [
          ...segments.slice(0, colors.length - 1),
          { key: "__other", label: "Other", value: segments.slice(colors.length - 1).reduce((s, x) => s + x.value, 0) },
        ]
      : segments;
  const total = folded.reduce((s, x) => s + x.value, 0);
  const share = (v: number) => (total ? (v / total) * 100 : 0);
  const dark = (color: string) => color === "var(--viz-4)" || color === "var(--viz-ord-1)";

  // Left edge of each part, worked out before rendering.
  const lefts = folded.map((_, i) =>
    folded.slice(0, i).reduce((sum, x) => sum + (x.value > 0 ? (share(x.value) / 100) * width : 0), 0)
  );
  return (
    <div>
      <div ref={ref} className="relative" onPointerLeave={() => setTip(null)}>
        {total === 0 ? (
          <ChartEmpty>Nothing recorded yet.</ChartEmpty>
        ) : (
          <div className="flex h-7 w-full gap-0.5" role="img" aria-label={`${title}: ${folded.map((s) => `${s.label} ${formatValue(s.value, unit)} (${share(s.value).toFixed(0)}%)`).join(", ")}`}>
            {folded.map((s, i) => {
              if (s.value <= 0) return null;
              const pct = share(s.value);
              const px = (pct / 100) * width;
              const text = `${pct.toFixed(0)}%`;
              const fits = px >= text.length * 7 + 12;
              const left = lefts[i];
              const color = colors[i];
              const show = () => setTip({ x: left + px / 2, y: 0, title: s.label, rows: [{ label: `${pct.toFixed(1)}% of ${formatValue(total, unit)}`, value: formatValue(s.value, unit) }] });
              return (
                <div
                  key={s.key}
                  tabIndex={0}
                  aria-label={`${s.label}: ${formatValue(s.value, unit)}, ${pct.toFixed(1)}%`}
                  onPointerMove={show}
                  onFocus={show}
                  onBlur={() => setTip(null)}
                  className="flex h-full items-center rounded-[4px] px-2 text-[11px] font-semibold outline-none hover:brightness-110 focus-visible:ring-2 focus-visible:ring-ring"
                  style={{ width: `${pct}%`, background: color, color: dark(color) ? "#0b0b0b" : "#ffffff" }}
                >
                  {fits ? text : null}
                </div>
              );
            })}
          </div>
        )}
        <Tooltip state={tip} width={width} />
      </div>
      {total > 0 ? (
        <div className="mt-2.5">
          <Legend items={folded.map((s, i) => ({ label: s.label, color: colors[i] }))} />
        </div>
      ) : null}
      <ChartTable
        caption={title}
        columns={["Part", "Value", "Share"]}
        rows={folded.map((s) => [s.label, formatValue(s.value, unit), total ? `${share(s.value).toFixed(1)}%` : "—"])}
      />
    </div>
  );
}
