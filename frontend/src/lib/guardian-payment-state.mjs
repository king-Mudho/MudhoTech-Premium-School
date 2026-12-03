/** Describe recorded state without treating a request as a completed payment. */
export function guardianPaymentStatus(attempt) {
  if (attempt.requires_review) return "Needs school review";
  if (attempt.status === "posted") return "Payment recorded";
  if (attempt.status === "confirmed") return "Confirmed; receipt pending";
  if (attempt.initiation_state === "unknown" || attempt.initiation_state === "sending") return "Confirmation pending";
  if (attempt.initiation_state === "awaiting") return "Awaiting payment confirmation";
  return "Not yet sent; contact the school before retrying";
}

/** A reviewed or unposted attempt must not invite another payment. */
export function hasUnresolvedGuardianPayment(attempts) {
  return attempts.some((attempt) => attempt.requires_review || attempt.status !== "posted");
}
