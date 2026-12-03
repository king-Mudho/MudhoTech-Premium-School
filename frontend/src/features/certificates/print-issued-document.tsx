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
const CARD_W = 85.6;
const CARD_H = 53.98;
const SHEET_W = 210;
const SHEET_H = 297;
const COLS = 2;
const ROWS = 4;
const GAP = 6;
const LEFT = (SHEET_W - (COLS * CARD_W + (COLS - 1) * GAP)) / 2;
const TOP = (SHEET_H - (ROWS * CARD_H + (ROWS - 1) * GAP)) / 2;
const PER_SHEET = COLS * ROWS;

function slot(index: number, mirrored: boolean) {
  const row = Math.floor(index / COLS);
  const column = index % COLS;
  // The back of a card printed long-edge duplex lands in the mirrored column.
  const col = mirrored ? COLS - 1 - column : column;
  return { x: LEFT + col * (CARD_W + GAP), y: TOP + row * (CARD_H + GAP) };
}

function CutMarks({ count, mirrored }: { count: number; mirrored: boolean }) {
  const lines: string[] = [];
  const off = 1;
  const len = 4;
  for (let i = 0; i < count; i += 1) {
    const { x, y } = slot(i, mirrored);
    for (const [cx, dx] of [[x, -1], [x + CARD_W, 1]] as const) {
      for (const [cy, dy] of [[y, -1], [y + CARD_H, 1]] as const) {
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

function SheetPage({
  cards,
  side,
}: {
  cards: { serial: string; artwork: DocumentArtwork }[];
  side: "front" | "back";
}) {
  const mirrored = side === "back";
  return (
    <div className="card-sheet-page" style={{ position: "relative", width: `${SHEET_W}mm`, height: `${SHEET_H}mm` }}>
      <CutMarks count={cards.length} mirrored={mirrored} />
      {cards.map((card, index) => {
        const { x, y } = slot(index, mirrored);
        const svg = side === "front" ? card.artwork.front : card.artwork.back;
        if (!svg) return null;
        return (
          <SvgImage
            key={`${card.serial}-${side}`}
            svg={svg}
            alt={`ID card ${card.serial}, ${side}`}
            style={{ position: "absolute", left: `${x}mm`, top: `${y}mm`, width: `${CARD_W}mm`, height: `${CARD_H}mm` }}
          />
        );
      })}
    </div>
  );
}

/**
 * ID cards at true CR80 size, eight to an A4 portrait sheet with corner cut
 * marks. Each sheet of fronts is followed by its backs, mirrored so a
 * long-edge duplex print lines each back up behind its front.
 */
export function CardSheet({ cards }: { cards: { serial: string; artwork: DocumentArtwork }[] }) {
  const sheets: (typeof cards)[] = [];
  for (let i = 0; i < cards.length; i += PER_SHEET) sheets.push(cards.slice(i, i + PER_SHEET));
  return (
    <article className="print-region print-a4-portrait hidden bg-white print:block">
      {sheets.flatMap((sheet, index) => [
        <SheetPage key={`${index}-front`} cards={sheet} side="front" />,
        ...(sheet.some((card) => card.artwork.back)
          ? [<SheetPage key={`${index}-back`} cards={sheet} side="back" />]
          : []),
      ])}
    </article>
  );
}
