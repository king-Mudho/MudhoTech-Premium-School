"use client";

/**
 * The certificate and ID-card template editor.
 *
 * What you see on the canvas is the server's own drawing of the layout (the
 * same code that draws issued certificates), refreshed shortly after each
 * change, with draggable element frames laid over it. So the preview cannot
 * drift from print: positions are millimetres, and text fitting, wrapping and
 * the safe-area and overlap checks all come from the server.
 *
 * An ID-card layout has a front and a back. One side is edited at a time;
 * element ids, the element limit, the one verification code and the one photo
 * count across both sides, as the server does.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlignCenterHorizontal,
  AlignCenterVertical,
  AlignEndHorizontal,
  AlignEndVertical,
  AlignHorizontalSpaceAround,
  AlignStartHorizontal,
  AlignStartVertical,
  AlignVerticalSpaceAround,
  Copy,
  Grid3x3,
  Image as ImageIcon,
  Loader2,
  Magnet,
  Minus,
  QrCode,
  Redo2,
  Ruler,
  Save,
  Square,
  Trash2,
  Type,
  Undo2,
  UserSquare,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SvgImage } from "@/features/certificates/svg-image";
import { cn } from "@/lib/utils";
import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import type {
  CertificateLayout,
  LayoutData,
  LayoutEditorOptions,
  LayoutElement,
  LayoutElementType,
  LayoutFinding,
  LayoutSide,
} from "@/types/certificates";

import {
  align,
  type Alignment,
  type Box,
  clampToPage,
  distribute,
  type Guide,
  type Handle,
  mm,
  newElement,
  newPhoto,
  newSignature,
  nextId,
  type Page,
  resize,
  snapMove,
  versionData,
} from "./geometry";
import { useHistory } from "./history";
import { ChecksPanel, LayersPanel, PagePanel, PropertiesPanel, VersionsPanel } from "./panels";

/** CSS pixels per millimetre at 100 % (96 dpi). */
const PX_PER_MM = 96 / 25.4;
const ZOOMS = [
  { value: "fit", label: "Fit" },
  { value: "0.5", label: "50 %" },
  { value: "1", label: "100 % (actual size)" },
  { value: "1.5", label: "150 %" },
];

function toData(layout: CertificateLayout): LayoutData {
  return versionData(layout.latest!);
}

/** The elements on one side of a layout. */
function sideEls(doc: LayoutData, back: boolean) {
  return back ? doc.back_elements : doc.elements;
}

/** The layout with one side's elements replaced. */
function withSideEls(doc: LayoutData, back: boolean, elements: LayoutElement[]): LayoutData {
  return back ? { ...doc, back_elements: elements } : { ...doc, elements };
}

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

function useDebounced<T>(value: T, delay: number) {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

function isTyping(target: EventTarget | null) {
  const el = target as HTMLElement | null;
  if (!el) return false;
  const tag = el.tagName;
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable || el.getAttribute("role") === "combobox";
}

export function LayoutEditor({
  layout,
  options,
  canEdit,
}: {
  layout: CertificateLayout;
  options: LayoutEditorOptions;
  canEdit: boolean;
}) {
  const queryClient = useQueryClient();
  const history = useHistory<LayoutData>(toData(layout));
  const doc = history.value;
  const [saved, setSaved] = useState(() => JSON.stringify(toData(layout)));
  const dirty = JSON.stringify(doc) !== saved;
  const editable = canEdit && !layout.is_archived;

  const pageInfo = options.pages.find((p) => p.key === doc.page)!;
  const page: Page = useMemo(
    () => ({ width: pageInfo.width_mm, height: pageInfo.height_mm, safe: pageInfo.safe_margin_mm ?? options.safe_margin_mm }),
    [pageInfo, options.safe_margin_mm]
  );
  const minQr = pageInfo.min_qr_mm ?? options.min_qr_mm;
  const isCard = layout.kind === "id_card";
  const fields = isCard ? options.card_fields : options.fields;

  const [side, setSide] = useState<LayoutSide>("front");
  const back = isCard && side === "back";
  const els = sideEls(doc, back);
  const allEls = [...doc.elements, ...doc.back_elements];

  const [selected, setSelected] = useState<string[]>([]);
  const [snap, setSnap] = useState(true);
  const [showGuides, setShowGuides] = useState(true);
  const [showRulers, setShowRulers] = useState(true);
  const [zoom, setZoom] = useState("fit");
  const [stress, setStress] = useState(false);
  const [guides, setGuides] = useState<Guide[]>([]);
  const [panel, setPanel] = useState<"element" | "layers" | "versions" | "checks">("element");
  const [note, setNote] = useState("");

  // ---------------------------------------------------------------- preview

  const debounced = useDebounced(doc, 300);
  const preview = useQuery({
    queryKey: ["certificates", "layout-preview", JSON.stringify(debounced), stress],
    queryFn: () => certificatesService.previewLayout({ ...debounced, stress }),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const findings: LayoutFinding[] = preview.data?.findings ?? [];
  const stale = preview.isFetching || debounced !== doc;
  const sideFindings = findings.filter((f) => (f.side ?? "front") === side);
  const problemIds = new Set(sideFindings.filter((f) => f.severity === "error").map((f) => f.element));
  const warningIds = new Set(sideFindings.filter((f) => f.severity === "warning").map((f) => f.element));
  const errorCount = findings.filter((f) => f.severity === "error").length;

  // ---------------------------------------------------------------- canvas size

  const viewport = useRef<HTMLDivElement>(null);
  const [viewportWidth, setViewportWidth] = useState(800);
  useEffect(() => {
    const el = viewport.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setViewportWidth(entry.contentRect.width));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  const rulerSize = showRulers ? 20 : 0;
  const scale = zoom === "fit" ? Math.max((viewportWidth - rulerSize - 4) / page.width, 0.5) : Number(zoom) * PX_PER_MM;

  // ---------------------------------------------------------------- editing helpers

  const update = useCallback(
    (fn: (elements: LayoutElement[]) => LayoutElement[], key?: string) => {
      history.commit(withSideEls(doc, back, fn(sideEls(doc, back))), key);
    },
    [doc, history, back]
  );

  const patchElement = useCallback(
    (id: string, patch: Partial<LayoutElement>, key?: string) => {
      update((els) => els.map((e) => (e.id === id ? ({ ...e, ...patch } as LayoutElement) : e)), key);
    },
    [update]
  );

  const selectedEls = els.filter((e) => selected.includes(e.id));
  const movable = selectedEls.filter((e) => !e.locked);

  function switchSide(next: LayoutSide) {
    setSide(next);
    setSelected([]);
  }

  function full() {
    if (allEls.length < options.max_elements) return false;
    toast.error(`A layout holds at most ${options.max_elements} elements${isCard ? " across both sides" : ""}.`);
    return true;
  }

  function place(el: LayoutElement) {
    update((list) => [...list, el]);
    setSelected([el.id]);
    setPanel("element");
  }

  function add(type: LayoutElementType, text?: string) {
    if (full()) return;
    place(newElement(type, allEls, page, text, minQr));
  }

  function addPhoto() {
    if (full()) return;
    place(newPhoto(allEls, page));
  }

  function addSignature(id: number) {
    const signatory = options.signatories.find((s) => s.id === id);
    if (!signatory || full()) return;
    place(newSignature(signatory, allEls, page));
  }

  function removeSelected() {
    const ids = new Set(movable.map((e) => e.id));
    if (ids.size === 0) return;
    update((list) => list.filter((e) => !ids.has(e.id)));
    setSelected([]);
  }

  function duplicateSelected() {
    if (selectedEls.length === 0) return;
    let all = [...allEls];
    const copies: LayoutElement[] = [];
    for (const el of selectedEls) {
      if (el.type === "qr") continue; // one code per layout
      if (el.type === "image" && el.source === "photo") continue; // one photo per card
      if (all.length >= options.max_elements) break;
      const id = nextId(el.type, all);
      const box = clampToPage({ x: el.x + 5, y: el.y + 5, w: el.w, h: el.h }, page);
      const copy = { ...el, ...box, id, name: `${el.name || el.type} copy`, locked: false } as LayoutElement;
      all = [...all, copy];
      copies.push(copy);
    }
    if (copies.length === 0) return;
    history.commit(withSideEls(doc, back, [...els, ...copies]));
    setSelected(copies.map((c) => c.id));
  }

  function applyBoxes(boxes: Map<string, Box>, key?: string) {
    update((list) => list.map((e) => (boxes.has(e.id) ? ({ ...e, ...clampToPage(boxes.get(e.id)!, page) } as LayoutElement) : e)), key);
  }

  function alignSelected(how: Alignment) {
    if (movable.length === 0) return;
    const boxes = align(movable, how, page);
    applyBoxes(new Map(movable.map((e, i) => [e.id, boxes[i]])));
  }

  function distributeSelected(axis: "x" | "y") {
    if (movable.length < 3) return;
    const boxes = distribute(movable, axis);
    applyBoxes(new Map(movable.map((e, i) => [e.id, boxes[i]])));
  }

  function moveLayer(id: string, direction: 1 | -1) {
    const index = els.findIndex((e) => e.id === id);
    const target = index + direction;
    if (index < 0 || target < 0 || target >= els.length) return;
    const list = [...els];
    [list[index], list[target]] = [list[target], list[index]];
    history.commit(withSideEls(doc, back, list));
  }

  function nudge(dx: number, dy: number) {
    if (movable.length === 0) return;
    applyBoxes(new Map(movable.map((e) => [e.id, { x: mm(e.x + dx), y: mm(e.y + dy), w: e.w, h: e.h }])), "nudge");
  }

  // ---------------------------------------------------------------- pointer: move and resize

  function startMove(event: React.PointerEvent, id: string) {
    if (event.button !== 0) return;
    event.preventDefault();
    (event.currentTarget as HTMLElement).focus();
    const additive = event.shiftKey || event.ctrlKey || event.metaKey;
    let ids: string[];
    if (additive) {
      ids = selected.includes(id) ? selected.filter((s) => s !== id) : [...selected, id];
    } else {
      ids = selected.includes(id) ? selected : [id];
    }
    setSelected(ids);
    setPanel("element");
    if (!editable || additive) return;

    const before = doc;
    const beforeEls = sideEls(before, back);
    const moving = beforeEls.filter((e) => ids.includes(e.id) && !e.locked);
    if (moving.length === 0) return;
    const others = beforeEls.filter((e) => !ids.includes(e.id));
    const union = {
      x: Math.min(...moving.map((e) => e.x)),
      y: Math.min(...moving.map((e) => e.y)),
      w: Math.max(...moving.map((e) => e.x + e.w)) - Math.min(...moving.map((e) => e.x)),
      h: Math.max(...moving.map((e) => e.y + e.h)) - Math.min(...moving.map((e) => e.y)),
    };
    const startX = event.clientX;
    const startY = event.clientY;
    let moved = false;
    let last = before;

    const onMove = (e: PointerEvent) => {
      const dx = (e.clientX - startX) / scale;
      const dy = (e.clientY - startY) / scale;
      if (!moved && Math.hypot(dx, dy) < 0.5) return;
      moved = true;
      let target = clampToPage({ ...union, x: union.x + dx, y: union.y + dy }, page);
      let found: Guide[] = [];
      if (snap && !e.altKey) {
        const snapped = snapMove(target, others, page);
        target = clampToPage(snapped.box, page);
        found = snapped.guides;
      }
      setGuides(found);
      const ddx = target.x - union.x;
      const ddy = target.y - union.y;
      last = withSideEls(
        before,
        back,
        beforeEls.map((el) =>
          moving.some((m) => m.id === el.id) ? ({ ...el, x: mm(el.x + ddx), y: mm(el.y + ddy) } as LayoutElement) : el
        )
      );
      history.preview(last, before);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onCancel);
      setGuides([]);
      if (moved) history.commit(last);
    };
    const onCancel = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onCancel);
      setGuides([]);
      history.cancelPreview();
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onCancel);
  }

  function startResize(event: React.PointerEvent, el: LayoutElement, handle: Handle) {
    if (event.button !== 0 || !editable || el.locked) return;
    event.preventDefault();
    event.stopPropagation();
    const before = doc;
    const startX = event.clientX;
    const startY = event.clientY;
    let moved = false;
    let last = before;
    const onMove = (e: PointerEvent) => {
      moved = true;
      const box = resize(el, handle, (e.clientX - startX) / scale, (e.clientY - startY) / scale, page, {
        square: el.type === "qr",
        minH: el.type === "line" ? 0.2 : 1,
        snap: snap && !e.altKey,
      });
      last = withSideEls(before, back, sideEls(before, back).map((x) => (x.id === el.id ? ({ ...x, ...box } as LayoutElement) : x)));
      history.preview(last, before);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      if (moved) history.commit(last);
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  }

  // ---------------------------------------------------------------- keyboard

  function onKeyDown(event: React.KeyboardEvent) {
    if (isTyping(event.target)) return;
    const mod = event.ctrlKey || event.metaKey;
    const key = event.key.toLowerCase();
    if (mod && key === "z" && !event.shiftKey) {
      event.preventDefault();
      if (editable) history.undo();
    } else if (mod && (key === "y" || (key === "z" && event.shiftKey))) {
      event.preventDefault();
      if (editable) history.redo();
    } else if (mod && key === "d") {
      event.preventDefault();
      if (editable) duplicateSelected();
    } else if (mod && key === "a") {
      event.preventDefault();
      setSelected(els.map((e) => e.id));
    } else if (key === "escape") {
      setSelected([]);
    } else if ((key === "delete" || key === "backspace") && editable && selected.length) {
      event.preventDefault();
      removeSelected();
    } else if (key.startsWith("arrow") && editable && selected.length) {
      event.preventDefault();
      const step = event.shiftKey ? 10 : event.altKey ? 0.1 : 1;
      nudge(key === "arrowleft" ? -step : key === "arrowright" ? step : 0, key === "arrowup" ? -step : key === "arrowdown" ? step : 0);
    }
  }

  // ---------------------------------------------------------------- unsaved work

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    // In-app links do not unload the page, so ask before following one.
    const guardLinks = (e: MouseEvent) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const link = (e.target as HTMLElement | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
      if (!link || link.target === "_blank" || link.origin !== window.location.origin) return;
      if (link.pathname === window.location.pathname) return;
      if (!window.confirm("You have unsaved changes to this layout. Leave without saving?")) {
        e.preventDefault();
        e.stopPropagation();
      }
    };
    window.addEventListener("beforeunload", warn);
    document.addEventListener("click", guardLinks, true);
    return () => {
      window.removeEventListener("beforeunload", warn);
      document.removeEventListener("click", guardLinks, true);
    };
  }, [dirty]);

  const save = useMutation({
    mutationFn: () => certificatesService.saveLayout(layout.id, { ...doc, note }),
    onSuccess: (result) => {
      const v = result.version;
      const data = versionData(v);
      setSaved(JSON.stringify(data));
      history.commit(data);
      setNote("");
      toast.success(result.created ? `Saved as version ${v.number}.` : "No changes since the last version.");
      void queryClient.invalidateQueries({ queryKey: ["certificates", "layouts"] });
      void queryClient.invalidateQueries({ queryKey: ["certificates", "layout-versions", layout.id] });
    },
    onError: (error) => toast.error(message(error, "Could not save the layout.")),
  });

  function loadVersion(data: LayoutData, number: number) {
    history.commit(data);
    setSelected([]);
    toast.message(`Version ${number} loaded. Save to make it the newest version.`);
  }

  // ---------------------------------------------------------------- render

  const single = selectedEls.length === 1 ? selectedEls[0] : null;
  const hasQr = allEls.some((e) => e.type === "qr");
  const hasPhoto = allEls.some((e) => e.type === "image" && e.source === "photo");
  const handles: Handle[] = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];

  return (
    <div className="space-y-3" onKeyDown={onKeyDown}>
      {/* Toolbar */}
      <div className="flex flex-wrap items-center gap-1 rounded-md border bg-card p-1.5" role="toolbar" aria-label="Layout tools">
        {isCard ? (
          <>
            <div className="flex rounded-md border p-0.5" role="group" aria-label="Side of the card">
              {(["front", "back"] as const).map((s) => {
                const errors = findings.filter((f) => f.severity === "error" && (f.side ?? "front") === s).length;
                return (
                  <button
                    key={s}
                    type="button"
                    aria-pressed={side === s}
                    onClick={() => switchSide(s)}
                    className={cn(
                      "rounded px-2.5 py-1 text-xs font-medium capitalize",
                      side === s ? "bg-primary text-primary-foreground" : "hover:bg-muted",
                      errors && side !== s && "text-destructive"
                    )}
                    title={errors ? `${errors} problem${errors === 1 ? "" : "s"} on the ${s}` : `Edit the ${s}`}
                  >
                    {s}
                    {errors ? ` (${errors})` : ""}
                  </button>
                );
              })}
            </div>
            <span className="mx-1 h-6 w-px bg-border" aria-hidden />
          </>
        ) : null}
        {editable ? (
          <>
            <Button size="sm" variant="ghost" onClick={() => add("text")} title="Add text">
              <Type className="size-4" aria-hidden /> Text
            </Button>
            <Select
              value=""
              onValueChange={(field) => {
                if (single?.type === "text") {
                  patchElement(single.id, { text: `${single.text}{{${field}}}` });
                } else {
                  add("text", `{{${field}}}`);
                }
              }}
            >
              <SelectTrigger size="sm" className="h-8 w-36" aria-label="Insert a field">
                <SelectValue placeholder="Insert field…" />
              </SelectTrigger>
              <SelectContent>
                {Object.entries(fields).map(([key, label]) => (
                  <SelectItem key={key} value={key}>
                    {label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button size="sm" variant="ghost" onClick={() => add("image")} title="Add the school logo">
              <ImageIcon className="size-4" aria-hidden /> Logo
            </Button>
            {isCard ? (
              <Button size="sm" variant="ghost" onClick={addPhoto} disabled={hasPhoto} title={hasPhoto ? "A card has one photo" : "Add the cardholder's photo"}>
                <UserSquare className="size-4" aria-hidden /> Photo
              </Button>
            ) : null}
            <Select value="" onValueChange={(v) => addSignature(Number(v))} disabled={!options.signatories.length}>
              <SelectTrigger size="sm" className="h-8 w-36" aria-label="Add a signature" title={options.signatories.length ? "Add a signatory's signature" : "Add signatories under Certificates → Signatories first"}>
                <SelectValue placeholder={options.signatories.length ? "Signature…" : "No signatories"} />
              </SelectTrigger>
              <SelectContent>
                {options.signatories.map((s) => (
                  <SelectItem key={s.id} value={String(s.id)}>
                    {s.name} · {s.title}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button size="sm" variant="ghost" onClick={() => add("qr")} disabled={hasQr} title={hasQr ? `A ${isCard ? "card" : "layout"} has one verification code` : "Add the verification code"}>
              <QrCode className="size-4" aria-hidden /> Code
            </Button>
            <Button size="icon" variant="ghost" className="size-8" onClick={() => add("line")} title="Add a line" aria-label="Add a line">
              <Minus className="size-4" aria-hidden />
            </Button>
            <Button size="icon" variant="ghost" className="size-8" onClick={() => add("rect")} title="Add a box" aria-label="Add a box">
              <Square className="size-4" aria-hidden />
            </Button>
            <span className="mx-1 h-6 w-px bg-border" aria-hidden />
            <Button size="icon" variant="ghost" className="size-8" onClick={history.undo} disabled={!history.canUndo} title="Undo (Ctrl+Z)" aria-label="Undo">
              <Undo2 className="size-4" aria-hidden />
            </Button>
            <Button size="icon" variant="ghost" className="size-8" onClick={history.redo} disabled={!history.canRedo} title="Redo (Ctrl+Y)" aria-label="Redo">
              <Redo2 className="size-4" aria-hidden />
            </Button>
            <Button size="icon" variant="ghost" className="size-8" onClick={duplicateSelected} disabled={selectedEls.length === 0} title="Duplicate (Ctrl+D)" aria-label="Duplicate">
              <Copy className="size-4" aria-hidden />
            </Button>
            <Button size="icon" variant="ghost" className="size-8" onClick={removeSelected} disabled={movable.length === 0} title="Delete (Del)" aria-label="Delete">
              <Trash2 className="size-4" aria-hidden />
            </Button>
            <span className="mx-1 h-6 w-px bg-border" aria-hidden />
            {(
              [
                ["left", AlignStartVertical, "Align left"],
                ["hcenter", AlignCenterVertical, "Centre horizontally"],
                ["right", AlignEndVertical, "Align right"],
                ["top", AlignStartHorizontal, "Align top"],
                ["vmiddle", AlignCenterHorizontal, "Centre vertically"],
                ["bottom", AlignEndHorizontal, "Align bottom"],
              ] as const
            ).map(([how, Icon, label]) => (
              <Button
                key={how}
                size="icon"
                variant="ghost"
                className="size-8"
                onClick={() => alignSelected(how)}
                disabled={movable.length === 0}
                title={`${label} (${movable.length === 1 ? "to the page" : "to the selection"})`}
                aria-label={label}
              >
                <Icon className="size-4" aria-hidden />
              </Button>
            ))}
            <Button size="icon" variant="ghost" className="size-8" onClick={() => distributeSelected("x")} disabled={movable.length < 3} title="Spread evenly across" aria-label="Distribute horizontally">
              <AlignHorizontalSpaceAround className="size-4" aria-hidden />
            </Button>
            <Button size="icon" variant="ghost" className="size-8" onClick={() => distributeSelected("y")} disabled={movable.length < 3} title="Spread evenly down" aria-label="Distribute vertically">
              <AlignVerticalSpaceAround className="size-4" aria-hidden />
            </Button>
            <span className="mx-1 h-6 w-px bg-border" aria-hidden />
          </>
        ) : null}
        <Button size="icon" variant={snap ? "secondary" : "ghost"} className="size-8" onClick={() => setSnap((v) => !v)} aria-pressed={snap} title="Snap to grid, guides and other elements (hold Alt to move freely)" aria-label="Snap">
          <Magnet className="size-4" aria-hidden />
        </Button>
        <Button size="icon" variant={showGuides ? "secondary" : "ghost"} className="size-8" onClick={() => setShowGuides((v) => !v)} aria-pressed={showGuides} title="Safe area and centre guides" aria-label="Guides">
          <Grid3x3 className="size-4" aria-hidden />
        </Button>
        <Button size="icon" variant={showRulers ? "secondary" : "ghost"} className="size-8" onClick={() => setShowRulers((v) => !v)} aria-pressed={showRulers} title="Rulers (mm)" aria-label="Rulers">
          <Ruler className="size-4" aria-hidden />
        </Button>
        <Select value={zoom} onValueChange={setZoom}>
          <SelectTrigger size="sm" className="h-8 w-40" aria-label="Zoom">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {ZOOMS.map((z) => (
              <SelectItem key={z.value} value={z.value}>
                {z.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <label className="ms-1 flex items-center gap-1.5 text-xs">
          <input type="checkbox" checked={stress} onChange={(e) => setStress(e.target.checked)} />
          Long-name test
        </label>
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_20rem]">
        {/* Canvas */}
        <div className="min-w-0 space-y-2">
          <div ref={viewport} className="relative overflow-auto rounded-md border bg-muted/40 p-0.5" style={{ maxHeight: "78vh" }}>
            <div className="relative" style={{ width: page.width * scale + rulerSize, height: page.height * scale + rulerSize }}>
              {showRulers ? <Rulers page={page} scale={scale} size={rulerSize} /> : null}
              <div
                className="absolute bg-white shadow-sm"
                style={{ left: rulerSize, top: rulerSize, width: page.width * scale, height: page.height * scale }}
                onPointerDown={(e) => {
                  if (e.target === e.currentTarget) setSelected([]);
                }}
                role="application"
                aria-label={`Canvas, ${pageInfo.label}${isCard ? `, ${side}` : ""}. Tab to an element, arrow keys move it, Delete removes it.`}
              >
                {preview.data ? (
                  <SvgImage
                    svg={back ? preview.data.back_svg : preview.data.svg}
                    alt={isCard ? `Card ${side} preview` : "Layout preview"}
                    className={cn("pointer-events-none absolute inset-0 size-full select-none transition-opacity", stale && "opacity-80")}
                  />
                ) : null}
                {preview.isError ? (
                  <p className="absolute inset-x-0 top-2 mx-auto w-fit rounded bg-destructive/10 px-2 py-1 text-xs text-destructive">
                    {message(preview.error, "Could not draw the preview.")}
                  </p>
                ) : null}
                {showGuides ? (
                  <>
                    <div
                      className="pointer-events-none absolute border border-dashed border-sky-500/70"
                      style={{ left: page.safe * scale, top: page.safe * scale, width: (page.width - 2 * page.safe) * scale, height: (page.height - 2 * page.safe) * scale }}
                      aria-hidden
                    />
                    <div className="pointer-events-none absolute inset-y-0 w-px bg-sky-500/30" style={{ left: (page.width / 2) * scale }} aria-hidden />
                    <div className="pointer-events-none absolute inset-x-0 h-px bg-sky-500/30" style={{ top: (page.height / 2) * scale }} aria-hidden />
                  </>
                ) : null}
                {guides.map((g, i) => (
                  <div
                    key={i}
                    className={cn("pointer-events-none absolute bg-fuchsia-500", g.axis === "x" ? "inset-y-0 w-px" : "inset-x-0 h-px")}
                    style={g.axis === "x" ? { left: g.at * scale } : { top: g.at * scale }}
                    aria-hidden
                  />
                ))}
                {els.map((el) => {
                  const isSel = selected.includes(el.id);
                  const minPx = 8;
                  const h = Math.max(el.h * scale, minPx);
                  const top = el.y * scale - (h - el.h * scale) / 2;
                  return (
                    <button
                      key={el.id}
                      type="button"
                      className={cn(
                        "absolute rounded-[1px] outline-none",
                        el.locked ? "cursor-default" : editable ? "cursor-move" : "cursor-pointer",
                        isSel ? "ring-2 ring-primary" : "ring-1 ring-transparent hover:ring-primary/50 focus-visible:ring-primary/70",
                        problemIds.has(el.id) && "ring-2 ring-destructive",
                        !problemIds.has(el.id) && warningIds.has(el.id) && !isSel && "ring-amber-500/70"
                      )}
                      style={{ left: el.x * scale, top, width: Math.max(el.w * scale, minPx), height: h }}
                      onPointerDown={(e) => startMove(e, el.id)}
                      onFocus={() => {
                        if (!selected.includes(el.id)) setSelected([el.id]);
                      }}
                      aria-label={`${el.name || el.type}, ${el.type}, ${el.x} by ${el.y} mm, ${el.w} by ${el.h} mm${el.locked ? ", locked" : ""}`}
                      aria-pressed={isSel}
                    >
                      {isSel && single?.id === el.id && editable && !el.locked
                        ? handles
                            .filter((hd) => el.type !== "line" || (el.w >= el.h ? hd === "e" || hd === "w" : hd === "n" || hd === "s"))
                            .map((hd) => <ResizeHandle key={hd} handle={hd} onPointerDown={(e) => startResize(e, el, hd)} />)
                        : null}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <span>
              {pageInfo.label}
              {isCard ? ` · ${side}` : ""} · {page.width} × {page.height} mm · safe area {page.safe} mm
            </span>
            {stale ? (
              <span className="inline-flex items-center gap-1">
                <Loader2 className="size-3 animate-spin" aria-hidden /> Updating preview
              </span>
            ) : null}
            {single ? (
              <span className="tabular-nums">
                {single.name || single.id}: x {single.x} · y {single.y} · {single.w} × {single.h} mm
                {single.type === "text" && preview.data?.fitted[single.id] !== undefined ? ` · printed at ${preview.data.fitted[single.id]} pt` : ""}
              </span>
            ) : null}
            <span>Arrows move 1 mm (Shift 10 mm, Alt 0.1 mm). Alt-drag ignores snapping.</span>
          </div>
        </div>

        {/* Side panels */}
        <div className="space-y-3">
          <div className="grid grid-cols-4 gap-1 rounded-md border bg-card p-1 text-xs" role="tablist" aria-label="Editor panels">
            {(
              [
                ["element", single ? "Element" : "Page"],
                ["layers", "Layers"],
                ["versions", "Versions"],
                ["checks", `Checks${errorCount ? ` (${errorCount})` : ""}`],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                role="tab"
                aria-selected={panel === key}
                className={cn("rounded px-1.5 py-1.5", panel === key ? "bg-primary text-primary-foreground" : "hover:bg-muted", key === "checks" && errorCount && panel !== key && "text-destructive")}
                onClick={() => setPanel(key)}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="rounded-md border bg-card p-3">
            {panel === "element" ? (
              single ? (
                <PropertiesPanel
                  key={single.id}
                  el={single}
                  page={page}
                  editable={editable}
                  fields={fields}
                  fitted={preview.data?.fitted[single.id]}
                  hasLogo={options.has_logo}
                  signatories={options.signatories}
                  minQr={minQr}
                  onPatch={(patch, key) => patchElement(single.id, patch, key)}
                />
              ) : selectedEls.length > 1 ? (
                <p className="text-sm text-muted-foreground">
                  {selectedEls.length} elements selected. Drag to move them together, or use the align and spread tools.
                </p>
              ) : (
                <PagePanel
                  doc={doc}
                  side={isCard ? side : null}
                  pageLabel={pageInfo.label}
                  designs={isCard ? options.card_designs : options.designs}
                  editable={editable}
                  onChange={(patch) => history.commit({ ...doc, ...patch }, "page")}
                />
              )
            ) : panel === "layers" ? (
              <LayersPanel
                elements={els}
                selected={selected}
                editable={editable}
                onSelect={(id) => setSelected([id])}
                onMove={moveLayer}
                onToggleLock={(id) => {
                  const el = els.find((e) => e.id === id)!;
                  patchElement(id, { locked: !el.locked });
                }}
              />
            ) : panel === "versions" ? (
              <VersionsPanel layoutId={layout.id} editable={editable} dirty={dirty} onLoad={loadVersion} />
            ) : (
              <ChecksPanel
                findings={findings}
                loading={preview.isLoading}
                twoSided={isCard}
                onSelect={(id, s) => {
                  if (isCard) setSide(s);
                  setSelected([id]);
                  setPanel("element");
                }}
              />
            )}
          </div>

          {editable ? (
            <div className="space-y-2 rounded-md border bg-card p-3">
              <div className="flex items-center justify-between">
                <Label htmlFor="layout-note" className="text-xs">
                  Save as a new version
                </Label>
                {dirty ? <Badge variant="secondary">Unsaved changes</Badge> : <span className="text-xs text-muted-foreground">Saved</span>}
              </div>
              <Input id="layout-note" maxLength={200} placeholder="What changed (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
              <Button className="w-full" onClick={() => save.mutate()} disabled={!dirty || save.isPending}>
                {save.isPending ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Save className="size-4" aria-hidden />} Save version
              </Button>
              {errorCount ? (
                <p className="text-xs text-destructive">
                  {errorCount} problem{errorCount === 1 ? "" : "s"} in the sample. You can save, but templates can only use a version without problems.
                </p>
              ) : null}
            </div>
          ) : layout.is_archived ? (
            <p className="rounded-md border bg-muted p-3 text-xs text-muted-foreground">This layout is archived and read-only.</p>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function ResizeHandle({ handle, onPointerDown }: { handle: Handle; onPointerDown: (e: React.PointerEvent) => void }) {
  const pos: Record<Handle, string> = {
    nw: "-left-1 -top-1 cursor-nwse-resize",
    n: "left-1/2 -top-1 -translate-x-1/2 cursor-ns-resize",
    ne: "-right-1 -top-1 cursor-nesw-resize",
    e: "-right-1 top-1/2 -translate-y-1/2 cursor-ew-resize",
    se: "-right-1 -bottom-1 cursor-nwse-resize",
    s: "left-1/2 -bottom-1 -translate-x-1/2 cursor-ns-resize",
    sw: "-left-1 -bottom-1 cursor-nesw-resize",
    w: "-left-1 top-1/2 -translate-y-1/2 cursor-ew-resize",
  };
  return <span className={cn("absolute size-2.5 rounded-[2px] border border-primary bg-white", pos[handle])} onPointerDown={onPointerDown} aria-hidden />;
}

function Rulers({ page, scale, size }: { page: Page; scale: number; size: number }) {
  const step = scale >= 3 ? 5 : 10;
  const xs = Array.from({ length: Math.floor(page.width / step) + 1 }, (_, i) => i * step);
  const ys = Array.from({ length: Math.floor(page.height / step) + 1 }, (_, i) => i * step);
  return (
    <div aria-hidden className="pointer-events-none select-none text-[9px] text-muted-foreground">
      <div className="absolute bg-muted" style={{ left: size, top: 0, height: size, width: page.width * scale }}>
        {xs.map((x) => (
          <span key={x} className="absolute bottom-0 border-l border-muted-foreground/50" style={{ left: x * scale, height: x % 50 === 0 ? 10 : 5 }}>
            {x % 50 === 0 ? <span className="absolute -top-2.5 left-0.5">{x}</span> : null}
          </span>
        ))}
      </div>
      <div className="absolute bg-muted" style={{ top: size, left: 0, width: size, height: page.height * scale }}>
        {ys.map((y) => (
          <span key={y} className="absolute right-0 border-t border-muted-foreground/50" style={{ top: y * scale, width: y % 50 === 0 ? 10 : 5 }}>
            {y % 50 === 0 ? <span className="absolute -left-2.5 top-0.5">{y}</span> : null}
          </span>
        ))}
      </div>
    </div>
  );
}
