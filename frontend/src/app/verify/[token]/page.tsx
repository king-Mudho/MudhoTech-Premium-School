"use client";

/**
 * Public check behind the QR code on a certificate or ID card.
 *
 * No sign-in. It shows only whether the document is genuine and current,
 * with the holder's initials, never their name, photo or details, so a
 * scanned code leaks nothing a finder could misuse.
 */

import { useQuery } from "@tanstack/react-query";
import { BadgeCheck, CircleAlert, CircleX, Clock, Loader2 } from "lucide-react";
import Image from "next/image";
import { useParams } from "next/navigation";

import { certificatesService } from "@/services/certificates";
import { ApiError } from "@/services/client";
import type { DocumentVerification } from "@/types/certificates";

function displayDate(value: string | null) {
  if (!value) return "";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

const STATES = {
  valid: { icon: BadgeCheck, tone: "text-emerald-700 bg-emerald-50 border-emerald-200", heading: "Genuine and current" },
  expired: { icon: Clock, tone: "text-amber-800 bg-amber-50 border-amber-200", heading: "Genuine, but expired" },
  revoked: { icon: CircleX, tone: "text-red-700 bg-red-50 border-red-200", heading: "Withdrawn by the school" },
} as const;

function Result({ result }: { result: DocumentVerification }) {
  const state = STATES[result.status];
  const Icon = state.icon;
  const rows: [string, string][] = [
    ["Document", result.title],
    ["Serial", result.serial],
    ["Holder", result.holder_initials || "—"],
    ["Issued", displayDate(result.issued_on)],
  ];
  if (result.valid_until) rows.push([result.status === "expired" ? "Expired" : "Valid until", displayDate(result.valid_until)]);
  if (result.revoked_on) rows.push(["Withdrawn", displayDate(result.revoked_on)]);
  return (
    <>
      <div className={`flex items-center gap-3 rounded-lg border p-4 ${state.tone}`} role="status">
        <Icon className="size-7 shrink-0" aria-hidden />
        <div>
          <p className="font-semibold">{state.heading}</p>
          <p className="text-sm opacity-90">Issued by {result.school}.</p>
        </div>
      </div>
      <dl className="mt-5 divide-y rounded-lg border text-sm">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4 px-4 py-2.5">
            <dt className="text-muted-foreground">{label}</dt>
            <dd className="text-right font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-xs text-muted-foreground">
        Compare the serial with the one printed on the document. To protect the holder, this page never shows names, photos or personal details.
      </p>
    </>
  );
}

export default function VerifyDocumentPage() {
  const params = useParams<{ token: string }>();
  const token = params.token ?? "";
  const check = useQuery({
    queryKey: ["verify", token],
    queryFn: () => certificatesService.verify(token),
    retry: false,
    enabled: token.length > 0,
  });

  const notFound = check.error instanceof ApiError && check.error.status === 404;
  const throttled = check.error instanceof ApiError && check.error.status === 429;

  return (
    <main className="flex min-h-dvh items-start justify-center bg-muted/30 px-4 py-10 sm:items-center">
      <div className="w-full max-w-md rounded-xl border bg-card p-6 shadow-sm">
        <div className="mb-5 flex items-center gap-3">
          <Image src="/mudhotech-logo.png" alt="" width={36} height={36} className="rounded-lg" priority />
          <div>
            <h1 className="text-lg font-semibold leading-tight">Document check</h1>
            <p className="text-xs text-muted-foreground">Certificates and ID cards</p>
          </div>
        </div>
        {check.isLoading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" aria-hidden /> Checking…</p>
        ) : check.data ? (
          <Result result={check.data} />
        ) : (
          <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-red-800" role="alert">
            <CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />
            <div className="text-sm">
              <p className="font-semibold">{notFound ? "No matching document" : throttled ? "Too many checks" : "Could not check right now"}</p>
              <p className="mt-1">
                {notFound
                  ? "This code does not match any document the school has issued. Treat the document as unverified and contact the school."
                  : throttled
                    ? "Please wait a minute and try again."
                    : "Please try again shortly."}
              </p>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
