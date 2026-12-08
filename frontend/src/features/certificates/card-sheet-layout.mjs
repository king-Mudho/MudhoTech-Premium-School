/**
 * Where ID cards sit on an A4 portrait print sheet. Pure geometry, in
 * millimetres, so it can be tested without a browser.
 *
 * Landscape cards go 2 × 4, portrait cards 3 × 3, both CR80 (85.6 × 53.98 mm)
 * with 6 mm gaps, centred on the sheet. Backs are mirrored left to right so
 * a long-edge duplex print lines each back up behind its front.
 */

export const CARD_LONG = 85.6;
export const CARD_SHORT = 53.98;
export const SHEET_W = 210;
export const SHEET_H = 297;
export const GAP = 6;

/**
 * @typedef {{ cardW: number, cardH: number, cols: number, rows: number, left: number, top: number }} Grid
 */

/**
 * @param {number} cardW
 * @param {number} cardH
 * @param {number} cols
 * @param {number} rows
 * @returns {Grid}
 */
function grid(cardW, cardH, cols, rows) {
  return {
    cardW,
    cardH,
    cols,
    rows,
    left: (SHEET_W - (cols * cardW + (cols - 1) * GAP)) / 2,
    top: (SHEET_H - (rows * cardH + (rows - 1) * GAP)) / 2,
  };
}

export const LANDSCAPE = grid(CARD_LONG, CARD_SHORT, 2, 4);
export const PORTRAIT = grid(CARD_SHORT, CARD_LONG, 3, 3);

/**
 * Top-left corner of card `index` on a sheet.
 * @param {number} index
 * @param {boolean} mirrored  true for the back of the sheet
 * @param {Grid} g
 * @returns {{ x: number, y: number }}
 */
export function slot(index, mirrored, g) {
  const row = Math.floor(index / g.cols);
  const column = index % g.cols;
  const col = mirrored ? g.cols - 1 - column : column;
  return { x: g.left + col * (g.cardW + GAP), y: g.top + row * (g.cardH + GAP) };
}

/**
 * @param {{ width_mm: number, height_mm: number }} artwork
 * @returns {boolean}
 */
export function isPortrait(artwork) {
  return artwork.height_mm > artwork.width_mm;
}

/**
 * Split cards into sheets: landscape cards first, then portrait, each in
 * groups that fit one sheet. A batch with both orientations gets separate
 * sheets for each.
 * @template {{ artwork: { width_mm: number, height_mm: number } }} T
 * @param {T[]} cards
 * @returns {{ name: "landscape" | "portrait", grid: Grid, cards: T[] }[]}
 */
export function sheetsFor(cards) {
  /** @type {{ name: "landscape" | "portrait", grid: Grid, cards: T[] }[]} */
  const sheets = [];
  for (const [name, g] of /** @type {const} */ ([["landscape", LANDSCAPE], ["portrait", PORTRAIT]])) {
    const group = cards.filter((c) => isPortrait(c.artwork) === (name === "portrait"));
    const per = g.cols * g.rows;
    for (let i = 0; i < group.length; i += per) sheets.push({ name, grid: g, cards: group.slice(i, i + per) });
  }
  return sheets;
}
