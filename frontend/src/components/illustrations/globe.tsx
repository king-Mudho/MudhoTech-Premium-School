/**
 * A soft 3D globe, drawn for this project (no third-party artwork).
 *
 * Shading comes from layered radial gradients: a bright ocean lit from the
 * upper left, a darker rim, raised green land with its own highlight and a
 * faint drop shadow, a gloss highlight and a soft shadow under the sphere.
 * The land shapes are stylised, not a map. Decorative only, so hidden from
 * assistive technology.
 */

import { useId } from "react";

export function Globe({ className }: { className?: string }) {
  const id = useId().replace(/:/g, "");
  const g = (name: string) => `${name}-${id}`;

  return (
    <svg viewBox="0 0 240 240" aria-hidden focusable="false" className={className}>
      <defs>
        <radialGradient id={g("ocean")} cx="36%" cy="32%" r="72%">
          <stop offset="0%" stopColor="#8fe3ff" />
          <stop offset="38%" stopColor="#2fb8f2" />
          <stop offset="78%" stopColor="#1784dc" />
          <stop offset="100%" stopColor="#0d5fb8" />
        </radialGradient>
        <radialGradient id={g("land")} cx="34%" cy="28%" r="80%">
          <stop offset="0%" stopColor="#b7f36b" />
          <stop offset="45%" stopColor="#6fd63f" />
          <stop offset="100%" stopColor="#2f9a2c" />
        </radialGradient>
        <radialGradient id={g("rim")} cx="50%" cy="50%" r="50%">
          <stop offset="72%" stopColor="#0b3f8a" stopOpacity="0" />
          <stop offset="100%" stopColor="#0b3f8a" stopOpacity="0.45" />
        </radialGradient>
        <radialGradient id={g("gloss")} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.85" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
        <radialGradient id={g("shadow")} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#000814" stopOpacity="0.45" />
          <stop offset="100%" stopColor="#000814" stopOpacity="0" />
        </radialGradient>
        <filter id={g("raise")} x="-20%" y="-20%" width="140%" height="140%">
          <feDropShadow dx="1.5" dy="2.5" stdDeviation="1.6" floodColor="#063a7a" floodOpacity="0.45" />
        </filter>
        <clipPath id={g("sphere")}>
          <circle cx="120" cy="114" r="96" />
        </clipPath>
      </defs>

      {/* shadow under the sphere */}
      <ellipse cx="120" cy="222" rx="70" ry="9" fill={`url(#${g("shadow")})`} />

      {/* ocean */}
      <circle cx="120" cy="114" r="96" fill={`url(#${g("ocean")})`} />

      {/* land, clipped to the sphere so it wraps round the edge */}
      <g clipPath={`url(#${g("sphere")})`} fill={`url(#${g("land")})`} filter={`url(#${g("raise")})`}>
        {/* upper left mass */}
        <path d="M46 62c10-14 30-22 48-20 9 1 12 8 22 8 8 0 14 6 11 13-3 6-12 6-16 12-4 7 2 15-4 21-7 7-18 0-26 5-7 4-6 15-14 18-9 3-16-6-21-13-6-9-8-19-8-29 0-6 3-11 8-15z" />
        {/* lower left, tapering south */}
        <path d="M70 126c9-4 20 0 26 8 6 7 5 17 11 24 5 6 4 15-2 21-7 7-9 18-16 24-6 5-13 1-14-6-1-8 2-16-2-23-4-8-13-12-14-21-1-10 2-23 11-27z" />
        {/* right side mass */}
        <path d="M150 70c10-6 24-5 34 2 8 6 18 8 22 17 4 10-2 20 2 30 3 9 12 15 10 25-2 9-13 12-18 19-6 8-6 20-15 24-8 3-15-5-17-13-2-9 4-18 1-27-3-10-15-14-17-24-2-11 3-23 12-29z" />
        {/* small islands */}
        <ellipse cx="142" cy="44" rx="9" ry="5" transform="rotate(-18 142 44)" />
        <ellipse cx="186" cy="182" rx="11" ry="6" transform="rotate(-30 186 182)" />
        <ellipse cx="118" cy="196" rx="7" ry="4" />
      </g>

      {/* darker rim gives the curve */}
      <circle cx="120" cy="114" r="96" fill={`url(#${g("rim")})`} />

      {/* gloss highlights */}
      <ellipse cx="86" cy="64" rx="38" ry="24" transform="rotate(-32 86 64)" fill={`url(#${g("gloss")})`} opacity="0.55" />
      <ellipse cx="74" cy="56" rx="10" ry="6" transform="rotate(-32 74 56)" fill="#ffffff" opacity="0.55" />
    </svg>
  );
}
