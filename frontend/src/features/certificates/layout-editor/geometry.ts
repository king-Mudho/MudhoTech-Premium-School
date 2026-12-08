/**
 * Pure helpers for the layout editor. Everything is in millimetres.
 */

import type { LayoutData, LayoutElement, LayoutElementType, LayoutVersion } from "@/types/certificates";

export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Page {
  width: number;
  height: number;
  safe: number;
}

/** Two decimals, like the server keeps. */
export function mm(value: number) {
  return Math.round(value * 100) / 100;
}

export function clampToPage(box: Box, page: Page): Box {
  const w = Math.min(box.w, page.width);
  const h = Math.min(box.h, page.height);
  return {
    x: mm(Math.min(Math.max(box.x, 0), page.width - w)),
    y: mm(Math.min(Math.max(box.y, 0), page.height - h)),
    w: mm(w),
    h: mm(h),
  };
}

export interface Guide {
  axis: "x" | "y";
  at: number;
}

/**
 * Snap a moving box to the page edges and centre, the safe area, and the
 * edges and centres of the other elements; otherwise to a 1 mm grid.
 */
export function snapMove(box: Box, others: Box[], page: Page, threshold = 1.5): { box: Box; guides: Guide[] } {
  const xTargets = [0, page.safe, page.width / 2, page.width - page.safe, page.width];
  const yTargets = [0, page.safe, page.height / 2, page.height - page.safe, page.height];
  for (const o of others) {
    xTargets.push(o.x, o.x + o.w / 2, o.x + o.w);
    yTargets.push(o.y, o.y + o.h / 2, o.y + o.h);
  }
  const guides: Guide[] = [];
  const snapAxis = (start: number, size: number, targets: number[], axis: "x" | "y") => {
    let best: { delta: number; at: number } | null = null;
    for (const edge of [start, start + size / 2, start + size]) {
      for (const t of targets) {
        const delta = t - edge;
        if (Math.abs(delta) <= threshold && (!best || Math.abs(delta) < Math.abs(best.delta))) {
          best = { delta, at: t };
        }
      }
    }
    if (best) {
      guides.push({ axis, at: best.at });
      return start + best.delta;
    }
    return Math.round(start);
  };
  return {
    box: { ...box, x: mm(snapAxis(box.x, box.w, xTargets, "x")), y: mm(snapAxis(box.y, box.h, yTargets, "y")) },
    guides,
  };
}

export type Handle = "n" | "s" | "e" | "w" | "ne" | "nw" | "se" | "sw";

export function resize(start: Box, handle: Handle, dx: number, dy: number, page: Page, opts: { square?: boolean; minH?: number; snap?: boolean }): Box {
  let { x, y, w, h } = start;
  const min = 1;
  const minH = opts.minH ?? min;
  if (handle.includes("e")) w = start.w + dx;
  if (handle.includes("s")) h = start.h + dy;
  if (handle.includes("w")) {
    w = start.w - dx;
    x = start.x + dx;
  }
  if (handle.includes("n")) {
    h = start.h - dy;
    y = start.y + dy;
  }
  if (opts.snap) {
    const r = (v: number) => Math.round(v);
    if (handle.includes("w")) x = r(x);
    if (handle.includes("n")) y = r(y);
    w = handle.includes("w") ? start.x + start.w - x : r(w);
    h = handle.includes("n") ? start.y + start.h - y : r(h);
  }
  if (w < min) {
    if (handle.includes("w")) x = start.x + start.w - min;
    w = min;
  }
  if (h < minH) {
    if (handle.includes("n")) y = start.y + start.h - minH;
    h = minH;
  }
  if (opts.square) {
    const side = Math.max(w, h);
    if (handle.includes("w")) x = start.x + start.w - side;
    if (handle.includes("n")) y = start.y + start.h - side;
    w = side;
    h = side;
  }
  // Keep it on the page.
  if (x < 0) {
    w += x;
    x = 0;
  }
  if (y < 0) {
    h += y;
    y = 0;
  }
  w = Math.min(w, page.width - x);
  h = Math.min(h, page.height - y);
  if (opts.square) {
    const side = Math.min(w, h);
    w = side;
    h = side;
  }
  return { x: mm(x), y: mm(y), w: mm(w), h: mm(h) };
}

export type Alignment = "left" | "hcenter" | "right" | "top" | "vmiddle" | "bottom";

/** Align to the page when one element is selected, to the selection otherwise. */
export function align(boxes: Box[], how: Alignment, page: Page): Box[] {
  const frame =
    boxes.length === 1
      ? { x: 0, y: 0, w: page.width, h: page.height }
      : {
          x: Math.min(...boxes.map((b) => b.x)),
          y: Math.min(...boxes.map((b) => b.y)),
          w: Math.max(...boxes.map((b) => b.x + b.w)) - Math.min(...boxes.map((b) => b.x)),
          h: Math.max(...boxes.map((b) => b.y + b.h)) - Math.min(...boxes.map((b) => b.y)),
        };
  return boxes.map((b) => {
    switch (how) {
      case "left":
        return { ...b, x: mm(frame.x) };
      case "hcenter":
        return { ...b, x: mm(frame.x + (frame.w - b.w) / 2) };
      case "right":
        return { ...b, x: mm(frame.x + frame.w - b.w) };
      case "top":
        return { ...b, y: mm(frame.y) };
      case "vmiddle":
        return { ...b, y: mm(frame.y + (frame.h - b.h) / 2) };
      case "bottom":
        return { ...b, y: mm(frame.y + frame.h - b.h) };
    }
  });
}

/** Equal gaps between three or more elements, keeping the outer two in place. */
export function distribute(boxes: Box[], axis: "x" | "y"): Box[] {
  if (boxes.length < 3) return boxes;
  const pos = axis === "x" ? "x" : "y";
  const size = axis === "x" ? "w" : "h";
  const order = boxes.map((b, i) => ({ b, i })).sort((a, c) => a.b[pos] - c.b[pos]);
  const first = order[0].b;
  const last = order[order.length - 1].b;
  const total = order.reduce((sum, { b }) => sum + b[size], 0);
  const gap = (last[pos] + last[size] - first[pos] - total) / (order.length - 1);
  const out = [...boxes];
  let cursor = first[pos];
  for (const { b, i } of order) {
    out[i] = { ...b, [pos]: mm(cursor) };
    cursor += b[size] + gap;
  }
  return out;
}

export function nextId(type: LayoutElementType, existing: LayoutElement[]) {
  const ids = new Set(existing.map((e) => e.id));
  let n = 1;
  while (ids.has(`${type}-${n}`)) n += 1;
  return `${type}-${n}`;
}

const TYPE_NAMES: Record<LayoutElementType, string> = {
  text: "Text",
  image: "School logo",
  qr: "Verification code",
  line: "Line",
  rect: "Box",
};

/** The editable part of a saved version. */
export function versionData(v: LayoutVersion): LayoutData {
  return {
    page: v.page, background: v.background, primary: v.primary, accent: v.accent, elements: v.elements,
    back_background: v.back_background ?? "", back_elements: v.back_elements ?? [],
  };
}

/** Cards are about a third the width of A4, so new elements start smaller there. */
function small(page: Page) {
  return page.width < 150;
}

/** A signature for one signatory, sized for a signing line, in the middle of the page. */
export function newSignature(signatory: { id: number; name: string }, existing: LayoutElement[], page: Page): LayoutElement {
  const w = small(page) ? 24 : 60;
  const h = small(page) ? 7 : 18;
  return {
    id: nextId("image", existing), name: `Signature · ${signatory.name}`.slice(0, 80), locked: false,
    type: "image", x: mm((page.width - w) / 2), y: mm((page.height - h) / 2), w, h,
    essential: false, source: "signature", signatory: signatory.id,
  };
}

/** The cardholder's photo: passport proportions (35 × 45), ID cards only. */
export function newPhoto(existing: LayoutElement[], page: Page): LayoutElement {
  const w = 20;
  const h = 25.7;
  return {
    id: nextId("image", existing), name: "Photo", locked: false,
    type: "image", x: mm((page.width - w) / 2), y: mm((page.height - h) / 2), w, h,
    essential: true, source: "photo",
  };
}

/** A new element in the middle of the page, inside the safe area. */
export function newElement(type: LayoutElementType, existing: LayoutElement[], page: Page, text = "New text", minQr = 18): LayoutElement {
  const id = nextId(type, existing);
  const base = { id, name: TYPE_NAMES[type], locked: false };
  const card = small(page);
  const centre = (w: number, h: number) => ({ x: mm((page.width - w) / 2), y: mm((page.height - h) / 2), w, h });
  switch (type) {
    case "text":
      return {
        ...base, type, ...(card ? centre(50, 5) : centre(100, 10)), essential: true, text, font: card ? "sans" : "serif",
        size_pt: card ? 8 : 14, min_size_pt: card ? 6 : 9,
        bold: false, italic: false, align: "center", valign: "middle", color: "#1f2937", uppercase: false,
        letter_spacing_pt: 0, line_height: 1.25,
      };
    case "image":
      return { ...base, type, ...(card ? centre(12, 12) : centre(25, 25)), essential: false, source: "school_logo" };
    case "qr": {
      const size = card ? Math.max(14, minQr) : Math.max(22, minQr);
      return { ...base, type, ...centre(size, size), essential: true, color: "#111111" };
    }
    case "line":
      return { ...base, type, ...(card ? centre(40, 0.3) : centre(80, 0.4)), essential: false, color: "#9ca3af", stroke_mm: card ? 0.3 : 0.4 };
    case "rect":
      return { ...base, type, ...(card ? centre(30, 15) : centre(60, 30)), essential: false, fill: "none", stroke: "#9ca3af", stroke_mm: card ? 0.3 : 0.4, radius_mm: 0 };
  }
}
