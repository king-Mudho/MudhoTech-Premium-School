import { strict as assert } from "node:assert";
import { test } from "node:test";
import { reportResult } from "../src/lib/report-result.mjs";

test("report results distinguish absence, a missing mark, zero, and a pass", () => {
  assert.equal(reportResult({ was_present: false, marks_obtained: null, passed: false }), "Absent");
  assert.equal(reportResult({ was_present: true, marks_obtained: null, passed: false }), "Not marked");
  assert.equal(reportResult({ was_present: true, marks_obtained: "0.00", passed: false }), "Fail");
  assert.equal(reportResult({ was_present: true, marks_obtained: "80.00", passed: true }), "Pass");
});
