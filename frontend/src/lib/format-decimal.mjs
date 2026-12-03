/** Format a decimal string without converting it to a floating-point number.
 * @param {unknown} value
 * @param {number} minimumFractionDigits
 * @returns {string}
 */
export function formatDecimal(value, minimumFractionDigits = 2) {
  if (typeof value !== "string" || !/^-?\d+(?:\.\d+)?$/.test(value)) return "—";
  const [integer, rawFraction = ""] = value.split(".");
  let fraction = rawFraction.padEnd(minimumFractionDigits, "0");
  while (fraction.length > minimumFractionDigits && fraction.endsWith("0")) fraction = fraction.slice(0, -1);
  return `${integer.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}${fraction ? `.${fraction}` : ""}`;
}
