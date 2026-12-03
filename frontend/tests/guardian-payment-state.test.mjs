import { strict as assert } from "node:assert";
import { test } from "node:test";
import { guardianPaymentStatus, hasUnresolvedGuardianPayment } from "../src/lib/guardian-payment-state.mjs";

test("a sent or uncertain payment is not described as paid", () => {
  assert.equal(guardianPaymentStatus({ status: "pending", initiation_state: "awaiting" }), "Awaiting payment confirmation");
  assert.equal(guardianPaymentStatus({ status: "pending", initiation_state: "unknown" }), "Confirmation pending");
  assert.equal(guardianPaymentStatus({ status: "confirmed" }), "Confirmed; receipt pending");
  assert.equal(guardianPaymentStatus({ status: "posted" }), "Payment recorded");
  assert.equal(guardianPaymentStatus({ status: "posted", requires_review: true }), "Needs school review");
});

test("unresolved or review-required payments block another request", () => {
  assert.equal(hasUnresolvedGuardianPayment([]), false);
  assert.equal(hasUnresolvedGuardianPayment([{ status: "posted", requires_review: false }]), false);
  assert.equal(hasUnresolvedGuardianPayment([{ status: "confirmed" }]), true);
  assert.equal(hasUnresolvedGuardianPayment([{ status: "pending" }]), true);
  assert.equal(hasUnresolvedGuardianPayment([{ status: "posted", requires_review: true }]), true);
});
