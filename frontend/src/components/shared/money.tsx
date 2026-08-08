/**
 * Money rendering.
 *
 * Money crosses the wire as a decimal STRING and is never parsed into a JS
 * number. Blueprint §8: 174 legacy views computed financial figures in the
 * browser with parseFloat, and PHP and JavaScript round differently. The
 * frontend displays what the backend calculated — it never calculates.
 */

import { cn } from "@/lib/utils";

export function MoneyDisplay({
  amount,
  currency = "$",
  decimals = 2,
  className,
}: {
  /** Decimal string from the API, e.g. "1250.0000". */
  amount: string | null | undefined;
  currency?: string;
  decimals?: number;
  className?: string;
}) {
  if (amount === null || amount === undefined || amount === "") {
    return <span className={cn("tabular-figures text-muted-foreground", className)}>—</span>;
  }

  // Formatting only — the value itself is never recomputed here.
  const [wholeRaw, fractionRaw = ""] = amount.split(".");
  const negative = wholeRaw.startsWith("-");
  const whole = negative ? wholeRaw.slice(1) : wholeRaw;
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const fraction = fractionRaw.padEnd(decimals, "0").slice(0, decimals);

  return (
    <span className={cn("tabular-figures whitespace-nowrap", className)}>
      {negative ? "-" : ""}
      {currency}
      {grouped}
      {decimals > 0 ? `.${fraction}` : ""}
    </span>
  );
}
