// components/learn/PackCredits.tsx
//
// The credit line of a Learn pack, like the small print on any published
// content: who puts it out, who wrote it, which version and when, and its
// license. Packs loaded before this existed have none, so it shows nothing.

import type { PackCredits as Credits } from "@/lib/api/learn";
import { cn } from "@/lib/utils";

/** "2026-12-04" -> "Dec 4, 2026" (a plain date, no time zone shift). */
export function releasedOn(day: string): string {
  const [y, m, d] = day.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

/** "CC-BY-SA-4.0" -> "CC BY-SA 4.0", the way Creative Commons writes it. */
export function licenseLabel(license: string): string {
  const m = license.match(/^CC-(.+)-(\d\.\d)$/);
  if (m) return `CC ${m[1]} ${m[2]}`;
  return license === "CC0-1.0" ? "CC0 1.0" : license;
}

export function PackCredits({
  pack,
  version,
  className,
}: {
  pack: Credits;
  version?: string;
  className?: string;
}) {
  const parts: string[] = [];
  if (pack.publisher) parts.push(`From ${pack.publisher}`);
  const writers = pack.authors.filter((a) => a !== pack.publisher);
  if (writers.length) parts.push(`written by ${writers.join(", ")}`);
  if (version) parts.push(pack.released ? `version ${version}, ${releasedOn(pack.released)}` : `version ${version}`);
  if (pack.license) parts.push(licenseLabel(pack.license));
  if (!pack.publisher && !pack.released) return null;
  return <p className={cn("text-xs text-comp-text-faint", className)}>{parts.join(" · ")}</p>;
}
