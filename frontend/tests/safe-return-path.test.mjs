import { strict as assert } from "node:assert";
import { test } from "node:test";
import { safeReturnPath } from "../src/lib/safe-return-path.mjs";

test("retains local return paths", () => {
  assert.equal(safeReturnPath("/learners?class=1#list"), "/learners?class=1#list");
});

test("rejects unsafe or missing return destinations", () => {
  for (const value of [null, "", "javascript:alert(1)", "https://example.com", "//example.com", "/\\example.com", "/\n/example.com"]) {
    assert.equal(safeReturnPath(value), "/dashboard");
  }
});
