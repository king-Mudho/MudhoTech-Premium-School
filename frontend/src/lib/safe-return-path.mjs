/**
 * Only allow local, root-relative destinations after signing in.
 * @param {string | null | undefined} value
 * @returns {string}
 */
export function safeReturnPath(value) {
  if (
    typeof value !== "string" ||
    !value.startsWith("/") ||
    value.startsWith("//") ||
    /[\\\u0000-\u001f\u007f]/.test(value)
  ) {
    return "/dashboard";
  }
  return value;
}
