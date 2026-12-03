"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowDown, ArrowUp, CircleAlert, Lock, LockOpen } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import type { LayoutData, LayoutEditorOptions, LayoutElement, LayoutFinding, LayoutSide } from "@/types/certificates";

import { clampToPage, type Page, versionData } from "./geometry";

type Patch = (patch: Partial<LayoutElement>, key?: string) => void;

/** A number box that keeps what is typed until it is a valid number. */
function NumberField({
  id,
  label,
  value,
  min,
  max,
  step = 0.5,
  disabled,
  suffix,
  onCommit,
}: {
  id: string;
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  disabled?: boolean;
  suffix?: string;
  onCommit: (value: number) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const shown = draft ?? String(value);
  return (
    <div className="space-y-1">
      <Label htmlFor={id} className="text-xs">
        {label}
        {suffix ? <span className="text-muted-foreground"> ({suffix})</span> : null}
      </Label>
      <Input
        id={id}
        type="number"
        inputMode="decimal"
        className="h-8"
        min={min}
        max={max}
        step={step}
        disabled={disabled}
        value={shown}
        onChange={(e) => {
          setDraft(e.target.value);
          const n = Number(e.target.value);
          if (e.target.value !== "" && Number.isFinite(n) && n >= min && n <= max) onCommit(Math.round(n * 100) / 100);
        }}
        onBlur={() => setDraft(null)}
      />
    </div>
  );
}

function ColourField({ id, label, value, disabled, allowNone, onCommit }: { id: string; label: string; value: string; disabled?: boolean; allowNone?: boolean; onCommit: (v: string) => void }) {
  const none = value === "none";
  return (
    <div className="space-y-1">
      <Label htmlFor={id} className="text-xs">
        {label}
      </Label>
      <div className="flex items-center gap-2">
        <input
          id={id}
          type="color"
          className="h-8 w-10 cursor-pointer rounded border bg-transparent disabled:cursor-not-allowed"
          value={none ? "#ffffff" : value}
          disabled={disabled || none}
          onChange={(e) => onCommit(e.target.value)}
        />
        <span className="font-mono text-xs text-muted-foreground">{none ? "none" : value}</span>
        {allowNone ? (
          <label className="ms-auto flex items-center gap-1 text-xs">
            <input type="checkbox" checked={none} disabled={disabled} onChange={(e) => onCommit(e.target.checked ? "none" : "#9ca3af")} />
            None
          </label>
        ) : null}
      </div>
    </div>
  );
}

function Toggle({ label, checked, disabled, onChange }: { label: string; checked: boolean; disabled?: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-1.5 text-xs">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

function Choice<T extends string>({ id, label, value, options, disabled, onChange }: { id: string; label: string; value: T; options: [T, string][]; disabled?: boolean; onChange: (v: T) => void }) {
  return (
    <div className="space-y-1">
      <Label htmlFor={id} className="text-xs">
        {label}
      </Label>
      <Select value={value} onValueChange={(v) => onChange(v as T)} disabled={disabled}>
        <SelectTrigger id={id} size="sm" className="h-8 w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {options.map(([v, l]) => (
            <SelectItem key={v} value={v}>
              {l}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export function PropertiesPanel({
  el,
  page,
  editable,
  fields,
  fitted,
  hasLogo,
  signatories,
  minQr,
  onPatch,
}: {
  el: LayoutElement;
  page: Page;
  editable: boolean;
  fields: Record<string, string>;
  fitted?: number;
  hasLogo: boolean;
  signatories: LayoutEditorOptions["signatories"];
  minQr: number;
  onPatch: Patch;
}) {
  const off = !editable || el.locked;
  const box = (patch: Partial<{ x: number; y: number; w: number; h: number }>, key: string) => {
    const next = clampToPage({ x: el.x, y: el.y, w: el.w, h: el.h, ...patch }, page);
    if (el.type === "qr") {
      const side = Math.max(Math.min(patch.w ?? patch.h ?? next.w, page.width - next.x, page.height - next.y), minQr);
      onPatch({ ...next, w: side, h: side }, key);
    } else {
      onPatch(next, key);
    }
  };
  const p = `el-${el.id}`;
  return (
    <div className="space-y-3">
      <div className="space-y-1">
        <Label htmlFor={`${p}-name`} className="text-xs">
          Name in the layers list
        </Label>
        <Input id={`${p}-name`} className="h-8" maxLength={60} value={el.name} disabled={!editable} onChange={(e) => onPatch({ name: e.target.value }, `${el.id}-name`)} />
      </div>

      {el.type === "text" ? (
        <div className="space-y-1">
          <Label htmlFor={`${p}-text`} className="text-xs">
            Text
          </Label>
          <Textarea id={`${p}-text`} rows={3} maxLength={600} value={el.text} disabled={off} onChange={(e) => onPatch({ text: e.target.value }, `${el.id}-text`)} />
          <p className="text-[11px] leading-snug text-muted-foreground">
            Fields in double braces are filled in when issued:{" "}
            {Object.keys(fields).map((f) => (
              <button
                key={f}
                type="button"
                disabled={off}
                className="me-1 font-mono text-primary hover:underline disabled:text-muted-foreground"
                onClick={() => onPatch({ text: `${el.text}{{${f}}}` })}
                title={fields[f]}
              >
                {`{{${f}}}`}
              </button>
            ))}
          </p>
        </div>
      ) : null}

      <div className="grid grid-cols-2 gap-2">
        <NumberField id={`${p}-x`} label="Left" suffix="mm" value={el.x} min={0} max={page.width} disabled={off} onCommit={(v) => box({ x: v }, `${el.id}-x`)} />
        <NumberField id={`${p}-y`} label="Top" suffix="mm" value={el.y} min={0} max={page.height} disabled={off} onCommit={(v) => box({ y: v }, `${el.id}-y`)} />
        <NumberField id={`${p}-w`} label={el.type === "qr" ? "Size" : "Width"} suffix="mm" value={el.w} min={el.type === "qr" ? minQr : 1} max={page.width} disabled={off} onCommit={(v) => box({ w: v }, `${el.id}-w`)} />
        {el.type !== "qr" ? (
          <NumberField id={`${p}-h`} label="Height" suffix="mm" value={el.h} min={el.type === "line" ? 0.2 : 1} max={page.height} step={el.type === "line" ? 0.1 : 0.5} disabled={off} onCommit={(v) => box({ h: v }, `${el.id}-h`)} />
        ) : null}
      </div>

      {el.type === "text" ? (
        <>
          <div className="grid grid-cols-2 gap-2">
            <Choice id={`${p}-font`} label="Typeface" value={el.font} options={[["serif", "Serif"], ["sans", "Sans serif"]]} disabled={off} onChange={(v) => onPatch({ font: v })} />
            <ColourField id={`${p}-color`} label="Colour" value={el.color} disabled={off} onCommit={(v) => onPatch({ color: v }, `${el.id}-color`)} />
            <NumberField id={`${p}-size`} label="Size" suffix="pt" value={el.size_pt} min={6} max={96} disabled={off} onCommit={(v) => onPatch({ size_pt: v, min_size_pt: Math.min(el.min_size_pt, v) }, `${el.id}-size`)} />
            <NumberField id={`${p}-min`} label="Smallest" suffix="pt" value={el.min_size_pt} min={6} max={el.size_pt} disabled={off} onCommit={(v) => onPatch({ min_size_pt: v }, `${el.id}-min`)} />
            <Choice id={`${p}-align`} label="Align" value={el.align} options={[["left", "Left"], ["center", "Centre"], ["right", "Right"]]} disabled={off} onChange={(v) => onPatch({ align: v })} />
            <Choice id={`${p}-valign`} label="In the box" value={el.valign} options={[["top", "Top"], ["middle", "Middle"], ["bottom", "Bottom"]]} disabled={off} onChange={(v) => onPatch({ valign: v })} />
            <NumberField id={`${p}-ls`} label="Letter spacing" suffix="pt" value={el.letter_spacing_pt} min={0} max={10} step={0.25} disabled={off} onCommit={(v) => onPatch({ letter_spacing_pt: v }, `${el.id}-ls`)} />
            <NumberField id={`${p}-lh`} label="Line height" value={el.line_height} min={1} max={2} step={0.05} disabled={off} onCommit={(v) => onPatch({ line_height: v }, `${el.id}-lh`)} />
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            <Toggle label="Bold" checked={el.bold} disabled={off} onChange={(v) => onPatch({ bold: v })} />
            <Toggle label="Italic" checked={el.italic} disabled={off} onChange={(v) => onPatch({ italic: v })} />
            <Toggle label="Capitals" checked={el.uppercase} disabled={off} onChange={(v) => onPatch({ uppercase: v })} />
          </div>
          <p className="text-xs text-muted-foreground">
            Text shrinks from {el.size_pt} pt down to {el.min_size_pt} pt to fit its box, and wraps onto more lines if the box is tall enough.
            {fitted !== undefined ? ` In this preview it prints at ${fitted} pt.` : ""}
          </p>
        </>
      ) : null}

      {el.type === "qr" ? (
        <>
          <ColourField id={`${p}-color`} label="Code colour" value={el.color} disabled={off} onCommit={(v) => onPatch({ color: v }, `${el.id}-color`)} />
          <p className="text-xs text-muted-foreground">
            A real, scannable code replaces this box when the document is issued. It stays square and at least {minQr} mm so a phone can read it. Keep a dark colour on a light background.
          </p>
        </>
      ) : null}

      {el.type === "image" && el.source === "signature" ? (
        <div className="space-y-2">
          <Label htmlFor={`${p}-signatory`} className="text-xs">Signed by</Label>
          <Select
            value={el.signatory ? String(el.signatory) : ""}
            onValueChange={(v) => {
              const who = signatories.find((s) => s.id === Number(v));
              onPatch({ signatory: Number(v), ...(who ? { name: `Signature · ${who.name}`.slice(0, 80) } : {}) }, `${el.id}-signatory`);
            }}
            disabled={off}
          >
            <SelectTrigger id={`${p}-signatory`} size="sm" className="h-8 w-full">
              <SelectValue placeholder="Choose a signatory" />
            </SelectTrigger>
            <SelectContent>
              {signatories.map((s) => (
                <SelectItem key={s.id} value={String(s.id)}>
                  {s.name} · {s.title}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {el.signatory && !signatories.some((s) => s.id === el.signatory) ? (
            <p className="text-xs text-amber-700">
              This signatory has been withdrawn or deleted. Choose someone else before templates can use this layout.
            </p>
          ) : (
            <p className="text-xs text-muted-foreground">
              Prints the signature in this box, sitting on its bottom edge. Put the name and title as text beneath it. You will be warned if it would print below 150 dpi.
            </p>
          )}
        </div>
      ) : null}

      {el.type === "image" && el.source === "photo" ? (
        <p className="text-xs text-muted-foreground">
          Prints the cardholder&apos;s photo, cropped to fill this box. Passport proportions (35 × 45) suit it best. A card issued to someone with no photo on file prints an outline and warns the issuer.
        </p>
      ) : null}

      {el.type === "image" && el.source === "school_logo" ? (
        <p className={cn("text-xs", hasLogo ? "text-muted-foreground" : "text-amber-700")}>
          {hasLogo
            ? "Prints the school logo from school settings, keeping its shape inside this box. You will be warned if it would print below 150 dpi."
            : "No school logo is set in school settings yet, so nothing prints here."}
        </p>
      ) : null}

      {el.type === "line" ? (
        <div className="grid grid-cols-2 gap-2">
          <ColourField id={`${p}-color`} label="Colour" value={el.color} disabled={off} onCommit={(v) => onPatch({ color: v }, `${el.id}-color`)} />
          <NumberField id={`${p}-sw`} label="Weight" suffix="mm" value={el.stroke_mm} min={0.1} max={5} step={0.1} disabled={off} onCommit={(v) => onPatch({ stroke_mm: v }, `${el.id}-sw`)} />
        </div>
      ) : null}

      {el.type === "rect" ? (
        <div className="grid grid-cols-2 gap-2">
          <ColourField id={`${p}-fill`} label="Fill" value={el.fill} allowNone disabled={off} onCommit={(v) => onPatch({ fill: v }, `${el.id}-fill`)} />
          <ColourField id={`${p}-stroke`} label="Border" value={el.stroke} allowNone disabled={off} onCommit={(v) => onPatch({ stroke: v }, `${el.id}-stroke`)} />
          <NumberField id={`${p}-sw`} label="Border weight" suffix="mm" value={el.stroke_mm} min={0} max={5} step={0.1} disabled={off} onCommit={(v) => onPatch({ stroke_mm: v }, `${el.id}-sw`)} />
          <NumberField id={`${p}-r`} label="Corners" suffix="mm" value={el.radius_mm} min={0} max={20} disabled={off} onCommit={(v) => onPatch({ radius_mm: v }, `${el.id}-r`)} />
        </div>
      ) : null}

      <div className="flex flex-wrap gap-x-4 gap-y-1 border-t pt-2">
        <Toggle label="Locked" checked={el.locked} disabled={!editable} onChange={(v) => onPatch({ locked: v })} />
        <Toggle label="Must stay in the safe area" checked={el.essential} disabled={off} onChange={(v) => onPatch({ essential: v })} />
      </div>
    </div>
  );
}

export function PagePanel({
  doc,
  side,
  pageLabel,
  designs,
  editable,
  onChange,
}: {
  doc: LayoutData;
  /** Set for ID cards, whose front and back each have a background. */
  side: LayoutSide | null;
  pageLabel: string;
  designs: { key: string; title: string }[];
  editable: boolean;
  onChange: (patch: Partial<LayoutData>) => void;
}) {
  const artwork = doc.page === "a4-landscape" || doc.page === "card-landscape";
  const back = side === "back";
  const backgrounds: [string, string][] = [
    ["none", "Plain white"],
    ["frame", side ? "Colour bands" : "Double-rule frame"],
    ...(artwork ? designs.map((d) => [`design:${d.key}`, `${d.title} artwork`] as [string, string]) : []),
  ];
  const value = back ? doc.back_background || "none" : doc.background;
  return (
    <div className="space-y-3">
      <p className="text-sm font-medium">{side ? (back ? "Back of the card" : "Front of the card") : "Page"}</p>
      <p className="text-xs text-muted-foreground">{pageLabel}. Select an element on the canvas or in Layers to change it.</p>
      <Choice
        id="page-bg"
        label={side ? `Background (${side})` : "Background"}
        value={value}
        options={backgrounds}
        disabled={!editable}
        onChange={(v) => onChange(back ? { back_background: v } : { background: v })}
      />
      {!artwork ? (
        <p className="text-xs text-muted-foreground">The design pack&apos;s artwork is landscape, so portrait {side ? "cards" : "pages"} use the {side ? "colour bands" : "frame"} or plain white.</p>
      ) : null}
      <div className="grid grid-cols-2 gap-2">
        <ColourField id="page-primary" label="Main colour" value={doc.primary} disabled={!editable} onCommit={(v) => onChange({ primary: v })} />
        <ColourField id="page-accent" label="Accent colour" value={doc.accent} disabled={!editable} onCommit={(v) => onChange({ accent: v })} />
      </div>
      <p className="text-xs text-muted-foreground">
        {side ? "The main and accent colours draw the colour bands on both sides." : "The main and accent colours draw the frame background."}
      </p>
    </div>
  );
}

const TYPE_LABEL: Record<LayoutElement["type"], string> = { text: "Text", image: "Image", qr: "Code", line: "Line", rect: "Box" };

export function LayersPanel({
  elements,
  selected,
  editable,
  onSelect,
  onMove,
  onToggleLock,
}: {
  elements: LayoutElement[];
  selected: string[];
  editable: boolean;
  onSelect: (id: string) => void;
  onMove: (id: string, direction: 1 | -1) => void;
  onToggleLock: (id: string) => void;
}) {
  // Top of the list is drawn last (on top).
  const ordered = [...elements].reverse();
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">Top of the list is drawn on top. {elements.length} elements.</p>
      <ul className="max-h-[28rem] space-y-1 overflow-auto">
        {ordered.map((el, i) => (
          <li key={el.id} className={cn("flex items-center gap-1 rounded border px-1.5 py-1", selected.includes(el.id) && "border-primary bg-primary/5")}>
            <button type="button" className="min-w-0 flex-1 truncate text-start text-xs" onClick={() => onSelect(el.id)}>
              <span className="text-muted-foreground">{TYPE_LABEL[el.type]} · </span>
              {el.name || el.id}
            </button>
            {editable ? (
              <>
                <Button size="icon" variant="ghost" className="size-6" aria-label={`Bring ${el.name || el.id} forward`} disabled={i === 0} onClick={() => onMove(el.id, 1)}>
                  <ArrowUp className="size-3" aria-hidden />
                </Button>
                <Button size="icon" variant="ghost" className="size-6" aria-label={`Send ${el.name || el.id} backward`} disabled={i === ordered.length - 1} onClick={() => onMove(el.id, -1)}>
                  <ArrowDown className="size-3" aria-hidden />
                </Button>
              </>
            ) : null}
            <Button
              size="icon"
              variant="ghost"
              className="size-6"
              aria-label={el.locked ? `Unlock ${el.name || el.id}` : `Lock ${el.name || el.id}`}
              aria-pressed={el.locked}
              disabled={!editable}
              onClick={() => onToggleLock(el.id)}
            >
              {el.locked ? <Lock className="size-3" aria-hidden /> : <LockOpen className="size-3 text-muted-foreground" aria-hidden />}
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function VersionsPanel({
  layoutId,
  editable,
  dirty,
  onLoad,
}: {
  layoutId: number;
  editable: boolean;
  dirty: boolean;
  onLoad: (data: LayoutData, number: number) => void;
}) {
  const queryClient = useQueryClient();
  const versions = useQuery({
    queryKey: ["certificates", "layout-versions", layoutId],
    queryFn: () => certificatesService.layoutVersions(layoutId),
  });
  const load = useMutation({
    mutationFn: (number: number) => certificatesService.layoutVersion(layoutId, number),
    onSuccess: (v) => onLoad(versionData(v), v.number),
    onError: (error) => toast.error(error instanceof ApiError ? error.message : "Could not open that version."),
  });
  if (versions.isLoading) return <p className="text-xs text-muted-foreground">Loading versions…</p>;
  if (versions.isError) return <p className="text-xs text-destructive">Could not load versions.</p>;
  const rows = versions.data ?? [];
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">
        Each save is kept. Opening an older version puts it in the editor as unsaved changes{dirty ? " (your current unsaved changes stay in undo)" : ""}; save to make it the newest.
      </p>
      <ul className="max-h-[28rem] space-y-1 overflow-auto">
        {rows.map((v, i) => (
          <li key={v.id} className="rounded border px-2 py-1.5 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-medium">Version {v.number}</span>
              {i === 0 ? <span className="rounded bg-muted px-1 text-[10px]">latest</span> : null}
              {v.template_count ? <span className="text-muted-foreground">used by {v.template_count}</span> : null}
              {editable && i > 0 ? (
                <Button size="sm" variant="ghost" className="ms-auto h-6 px-2 text-xs" disabled={load.isPending} onClick={() => load.mutate(v.number)}>
                  Open
                </Button>
              ) : null}
            </div>
            <p className="text-muted-foreground">
              {v.note || "No note"} · {v.created_by_name || "system"} · {new Date(v.created_at).toLocaleString()}
            </p>
          </li>
        ))}
      </ul>
      <Button size="sm" variant="outline" className="w-full" onClick={() => void queryClient.invalidateQueries({ queryKey: ["certificates", "layout-versions", layoutId] })}>
        Refresh
      </Button>
    </div>
  );
}

export function ChecksPanel({
  findings,
  loading,
  twoSided = false,
  onSelect,
}: {
  findings: LayoutFinding[];
  loading: boolean;
  /** ID cards: say which side each finding is on. */
  twoSided?: boolean;
  onSelect: (id: string, side: LayoutSide) => void;
}) {
  if (loading) return <p className="text-xs text-muted-foreground">Checking…</p>;
  const errors = findings.filter((f) => f.severity === "error");
  const warnings = findings.filter((f) => f.severity === "warning");
  if (findings.length === 0) return <p className="text-sm text-emerald-700">No problems: everything fits, and essential items are inside the safe area.</p>;
  const row = (f: LayoutFinding, i: number) => (
    <li key={`${f.code}-${f.element}-${i}`}>
      <button
        type="button"
        disabled={!f.element}
        onClick={() => f.element && onSelect(f.element, f.side ?? "front")}
        className={cn("flex w-full items-start gap-1.5 rounded px-1.5 py-1 text-start text-xs hover:bg-muted", f.severity === "error" ? "text-destructive" : "text-amber-800")}
      >
        {f.severity === "error" ? <CircleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden /> : <AlertTriangle className="mt-0.5 size-3.5 shrink-0" aria-hidden />}
        <span>
          {twoSided ? <span className="me-1 font-medium capitalize">{f.side ?? "front"}:</span> : null}
          {f.message}
        </span>
      </button>
    </li>
  );
  return (
    <div className="space-y-2">
      {errors.length ? (
        <>
          <p className="text-xs font-medium text-destructive">Problems ({errors.length}): templates cannot use this version until they are fixed.</p>
          <ul className="space-y-0.5">{errors.map(row)}</ul>
        </>
      ) : null}
      {warnings.length ? (
        <>
          <p className="text-xs font-medium text-amber-800">Warnings ({warnings.length})</p>
          <ul className="space-y-0.5">{warnings.map(row)}</ul>
        </>
      ) : null}
    </div>
  );
}
