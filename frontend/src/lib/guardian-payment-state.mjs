/** Describe recorded state without treating a request as a completed payment. */
export function guardianPaymentStatus(attempt) {
  if (attempt.requires_review) return "Needs school review";
  if (attempt.status === "posted") return "Payment recorded";
  if (attempt.status === "failed") return "Not paid: cancelled or declined. You can start a new payment.";
  if (attempt.status === "confirmed") return "Confirmed; receipt pending";
  if (attempt.initiation_state === "unknown" || attempt.initiation_state === "sending") return "Confirmation pending";
  if (attempt.initiation_state === "awaiting") return "Awaiting payment confirmation";
  return "Not yet sent; contact the school before retrying";
}

/** A reviewed or unposted attempt must not invite another payment; a closed, unpaid one does not block. */
export function hasUnresolvedGuardianPayment(attempts) {
  return attempts.some((attempt) => attempt.requires_review || (attempt.status !== "posted" && attempt.status !== "failed"));
}
