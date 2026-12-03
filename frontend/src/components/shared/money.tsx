/**
 * Money rendering.
 *
 * Money crosses the wire as a decimal STRING and is never parsed into a JS
 * number. Blueprint §8: 174 legacy views computed financial figures in the
 * browser with parseFloat, and PHP and JavaScript round differently. The
 * frontend displays what the backend calculated — it never calculates.
 */

import { cn } from "@/lib/utils";
import { formatDecimal } from "@/lib/format-decimal.mjs";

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

  const formatted = formatDecimal(amount, decimals);
  if (formatted === "—") return <span className={className}>—</span>;
  const negative = formatted.startsWith("-");

  return (
    <span className={cn("tabular-figures whitespace-nowrap", className)}>
      {negative ? "-" : ""}
      {currency}
      {negative ? formatted.slice(1) : formatted}
    </span>
  );
}
