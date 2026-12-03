import { strict as assert } from "node:assert";
import { test } from "node:test";

import {
  GAP,
  LANDSCAPE,
  PORTRAIT,
  SHEET_H,
  SHEET_W,
  sheetsFor,
  slot,
} from "../src/features/certificates/card-sheet-layout.mjs";

const card = (w, h, id) => ({ id, artwork: { width_mm: w, height_mm: h } });

function boxes(g, mirrored = false) {
  return Array.from({ length: g.cols * g.rows }, (_, i) => ({ ...slot(i, mirrored, g), w: g.cardW, h: g.cardH }));
}

for (const [name, g, perSheet] of [["landscape", LANDSCAPE, 8], ["portrait", PORTRAIT, 9]]) {
  test(`${name} cards: ${perSheet} to a sheet, true size, all on the page`, () => {
    assert.equal(g.cols * g.rows, perSheet);
    for (const b of boxes(g)) {
      assert.ok(b.x >= 5 && b.y >= 5, "at least 5 mm from the sheet's top-left edge");
      assert.ok(b.x + b.w <= SHEET_W - 5 && b.y + b.h <= SHEET_H - 5, "and from its bottom-right edge");
    }
    assert.deepEqual([g.cardW, g.cardH].sort(), [53.98, 85.6].sort());
  });

  test(`${name} cards never touch and keep the gap for cutting`, () => {
    const all = boxes(g);
    for (let i = 0; i < all.length; i += 1) {
      for (let j = i + 1; j < all.length; j += 1) {
        const a = all[i];
        const b = all[j];
        const apartX = Math.max(b.x - (a.x + a.w), a.x - (b.x + b.w));
        const apartY = Math.max(b.y - (a.y + a.h), a.y - (b.y + b.h));
        assert.ok(Math.max(apartX, apartY) >= GAP - 1e-9, `cards ${i} and ${j} are at least ${GAP} mm apart`);
      }
    }
  });

  test(`${name} backs are mirrored so they line up behind their fronts`, () => {
    for (let i = 0; i < g.cols * g.rows; i += 1) {
      const front = slot(i, false, g);
      const back = slot(i, true, g);
      assert.equal(back.y, front.y, "same row");
      assert.ok(Math.abs(front.x + g.cardW / 2 - (SHEET_W - (back.x + g.cardW / 2))) < 1e-9, "mirrored across the sheet");
    }
  });
}

test("a mixed batch gets separate landscape and portrait sheets", () => {
  const cards = [
    ...Array.from({ length: 10 }, (_, i) => card(85.6, 53.98, `L${i}`)),
    ...Array.from({ length: 4 }, (_, i) => card(53.98, 85.6, `P${i}`)),
  ];
  const sheets = sheetsFor(cards);
  assert.deepEqual(sheets.map((s) => [s.name, s.cards.length]), [["landscape", 8], ["landscape", 2], ["portrait", 4]]);
  assert.equal(sheets[2].grid, PORTRAIT);
  assert.deepEqual(sheets.flatMap((s) => s.cards.map((c) => c.id)), cards.map((c) => c.id), "no card lost or repeated");
});

test("an empty batch has no sheets", () => {
  assert.deepEqual(sheetsFor([]), []);
});
