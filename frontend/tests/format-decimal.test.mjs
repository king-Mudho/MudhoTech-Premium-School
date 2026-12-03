import { strict as assert } from "node:assert";
import { test } from "node:test";
import { formatDecimal } from "../src/lib/format-decimal.mjs";

test("formats exact decimal strings without losing significant digits", () => {
  assert.equal(formatDecimal("99999999999999.9999"), "99,999,999,999,999.9999");
  assert.equal(formatDecimal("-1234.5000"), "-1,234.50");
  assert.equal(formatDecimal("0.0001"), "0.0001");
  assert.equal(formatDecimal("0"), "0.00");
  assert.equal(formatDecimal("2.3", 4), "2.3000");
  assert.equal(formatDecimal(null), "—");
});
