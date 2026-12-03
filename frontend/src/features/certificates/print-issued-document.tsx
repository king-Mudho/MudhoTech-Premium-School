import { SvgImage } from "@/features/certificates/svg-image";
import type { DocumentArtwork, IssuedDocument } from "@/types/certificates";

/**
 * What gets printed for an issued document.
 *
 * With frozen design artwork, it prints at true size: a certificate fills an
 * A4 landscape page edge to edge; ID cards go on an A4 sheet (see CardSheet).
 * Without artwork, the older plain layout is printed as before.
 */
export function PrintIssuedDocument({
  document,
  artwork,
}: {
  document: IssuedDocument;
  artwork?: DocumentArtwork | null;
}) {
  const card = document.kind === "id_card";
  if (artwork) {
    if (card) return <CardSheet cards={[{ serial: document.serial, artwork }]} />;
    return (
      <article className="print-region print-a4-landscape hidden bg-white print:block">
        <SvgImage
          svg={artwork.front}
          alt={`Certificate ${document.serial}`}
          style={{ width: `${artwork.width_mm}mm`, height: `${artwork.height_mm}mm`, display: "block" }}
        />
      </article>
    );
  }
  if (card) {
    const [title, ...fields] = document.rendered_body.split("\n");
    return <article className="print-region id-card-print hidden bg-white text-black print:block">
      <div className="px-3 py-2 text-center text-xs font-bold uppercase tracking-wide text-white" style={{ backgroundColor: document.rendered_design?.header_colour || "#0466c1", printColorAdjust: "exact" }}>{title || document.rendered_design?.template_name || document.template_name}</div>
      <div className="px-3 py-2"><p className="whitespace-pre-wrap break-words text-[10px] leading-snug">{fields.join("\n")}</p>
        <div className="mt-2 flex flex-wrap justify-between gap-x-2 border-t border-slate-300 pt-1 text-[8px]"><span>Issued: {document.issued_on}</span>{document.valid_until ? <span>Valid until: {document.valid_until}</span> : null}<span>Serial: {document.serial}</span></div>
      </div>
    </article>;
  }
  return <article className="print-region hidden bg-white p-10 text-black print:block">
    <div className="border-2 border-[#0466c1] p-2"><div className="border border-slate-300 px-8 py-12 text-center">
      {document.rendered_design?.center_header ? <p className="mb-4 whitespace-pre-wrap break-words text-sm font-semibold">{document.rendered_design.center_header}</p> : null}
      <p className="text-xs font-bold uppercase tracking-[0.25em] text-[#0466c1]">Certificate</p>
      <h1 className="mt-4 text-3xl font-semibold tracking-tight">{document.rendered_design?.template_name || document.template_name}</h1>
      <div className="mx-auto mt-4 w-20 border-t-2 border-[#0466c1]" />
      <p className="my-12 whitespace-pre-wrap break-words text-lg leading-relaxed">{document.rendered_body}</p>
      {document.rendered_design?.center_footer ? <p className="mb-8 whitespace-pre-wrap break-words text-sm">{document.rendered_design.center_footer}</p> : null}
      <div className="flex justify-between gap-4 border-t border-slate-300 pt-4 text-left text-xs"><span>Issued: {document.issued_on}</span><span>Serial: {document.serial}</span></div>
    </div></div>
  </article>;
}

// ------------------------------------------------------------------ card sheet

/** ISO/IEC 7810 ID-1 (CR80), in millimetres. */
const CARD_LONG = 85.6;
const CARD_SHORT = 53.98;
const SHEET_W = 210;
const SHEET_H = 297;
const GAP = 6;

interface Grid {
  cardW: number;
  cardH: number;
  cols: number;
  rows: number;
  left: number;
  top: number;
}

function grid(cardW: number, cardH: number, cols: number, rows: number): Grid {
  return {
    cardW, cardH, cols, rows,
    left: (SHEET_W - (cols * cardW + (cols - 1) * GAP)) / 2,
    top: (SHEET_H - (rows * cardH + (rows - 1) * GAP)) / 2,
  };
}

/** Landscape cards: 2 × 4. Portrait cards: 3 × 3. Both fit A4 portrait with 6 mm gaps. */
const LANDSCAPE = grid(CARD_LONG, CARD_SHORT, 2, 4);
const PORTRAIT = grid(CARD_SHORT, CARD_LONG, 3, 3);

function slot(index: number, mirrored: boolean, g: Grid) {
  const row = Math.floor(index / g.cols);
  const column = index % g.cols;
  // The back of a card printed long-edge duplex lands in the mirrored column.
  const col = mirrored ? g.cols - 1 - column : column;
  return { x: g.left + col * (g.cardW + GAP), y: g.top + row * (g.cardH + GAP) };
}

function CutMarks({ count, mirrored, g }: { count: number; mirrored: boolean; g: Grid }) {
  const lines: string[] = [];
  const off = 1;
  const len = 4;
  for (let i = 0; i < count; i += 1) {
    const { x, y } = slot(i, mirrored, g);
    for (const [cx, dx] of [[x, -1], [x + g.cardW, 1]] as const) {
      for (const [cy, dy] of [[y, -1], [y + g.cardH, 1]] as const) {
        lines.push(`M${cx + dx * off} ${cy}h${dx * len}`, `M${cx} ${cy + dy * off}v${dy * len}`);
      }
    }
  }
  return (
    <svg
      aria-hidden
      viewBox={`0 0 ${SHEET_W} ${SHEET_H}`}
      style={{ position: "absolute", inset: 0, width: `${SHEET_W}mm`, height: `${SHEET_H}mm` }}
    >
      <path d={lines.join("")} stroke="#000" strokeWidth={0.15} fill="none" />
    </svg>
  );
}

type SheetCard = { serial: string; artwork: DocumentArtwork };

function SheetPage({ cards, side, g }: { cards: SheetCard[]; side: "front" | "back"; g: Grid }) {
  const mirrored = side === "back";
  return (
    <div className="card-sheet-page" style={{ position: "relative", width: `${SHEET_W}mm`, height: `${SHEET_H}mm` }}>
      <CutMarks count={cards.length} mirrored={mirrored} g={g} />
      {cards.map((card, index) => {
        const { x, y } = slot(index, mirrored, g);
        const svg = side === "front" ? card.artwork.front : card.artwork.back;
        if (!svg) return null;
        return (
          <SvgImage
            key={`${card.serial}-${side}`}
            svg={svg}
            alt={`ID card ${card.serial}, ${side}`}
            style={{ position: "absolute", left: `${x}mm`, top: `${y}mm`, width: `${g.cardW}mm`, height: `${g.cardH}mm` }}
          />
        );
      })}
    </div>
  );
}

function isPortrait(artwork: DocumentArtwork) {
  return artwork.height_mm > artwork.width_mm;
}

/**
 * ID cards at true CR80 size on A4 portrait sheets with corner cut marks:
 * eight landscape cards or nine portrait cards to a sheet. A batch with both
 * orientations gets separate sheets for each. Each sheet of fronts is
 * followed by its backs, mirrored so a long-edge duplex print lines each back
 * up behind its front.
 */
export function CardSheet({ cards }: { cards: SheetCard[] }) {
  const groups: [string, Grid, SheetCard[]][] = [
    ["landscape", LANDSCAPE, cards.filter((c) => !isPortrait(c.artwork))],
    ["portrait", PORTRAIT, cards.filter((c) => isPortrait(c.artwork))],
  ];
  const pages: React.ReactNode[] = [];
  for (const [name, g, group] of groups) {
    const per = g.cols * g.rows;
    for (let i = 0; i < group.length; i += per) {
      const sheet = group.slice(i, i + per);
      pages.push(<SheetPage key={`${name}-${i}-front`} cards={sheet} side="front" g={g} />);
      if (sheet.some((card) => card.artwork.back)) {
        pages.push(<SheetPage key={`${name}-${i}-back`} cards={sheet} side="back" g={g} />);
      }
    }
  }
  return <article className="print-region print-a4-portrait hidden bg-white print:block">{pages}</article>;
}
