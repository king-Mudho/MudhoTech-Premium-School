/** Describe the recorded result without treating a missing mark as zero. */
export function reportResult(subject) {
  if (!subject.was_present) return "Absent";
  if (subject.marks_obtained == null) return "Not marked";
  return subject.passed ? "Pass" : "Fail";
}
