import { strict as assert } from "node:assert";
import { test } from "node:test";
import { admissionDraftParts } from "../src/lib/admission-draft.mjs";

const empty = { contact: "", relationship: "", phone: "", guardian: "", version: "", consent: false };

test("a draft can omit emergency contacts and consent", () => {
  const parts = admissionDraftParts(empty);
  assert.equal(parts.valid, true);
  assert.deepEqual(parts.contacts, []);
  assert.deepEqual(parts.consents, []);
});

test("incomplete contact or unacknowledged consent cannot be silently discarded", () => {
  assert.equal(admissionDraftParts({ ...empty, contact: "Aunt" }).valid, false);
  const unacknowledged = admissionDraftParts({ ...empty, guardian: "12", version: "v1" });
  assert.equal(unacknowledged.valid, false);
  assert.deepEqual(unacknowledged.consents, []);
});

test("only an actual complete acknowledgement creates consent records", () => {
  const parts = admissionDraftParts({ contact: "  Name ", relationship: " Aunt ", phone: " 077 ", guardian: "12", version: " v1 ", consent: true });
  assert.equal(parts.valid, true);
  assert.deepEqual(parts.contacts, [{ full_name: "Name", relationship: "Aunt", phone: "077", priority: 1 }]);
  assert.deepEqual(parts.consents.map((item) => item.kind), ["enrolment", "rules", "privacy"]);
  assert.ok(parts.consents.every((item) => item.guardian === 12 && item.granted && item.version === "v1"));
});
