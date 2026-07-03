// frontend/components/competition/HexBadge.tsx
//
// Team token: the hex/territory motif. Reserved for team and territory
// contexts only — don't reach for this shape for generic decoration.

import { cn } from "@/lib/utils";

const TEAM_PALETTE = [
  "var(--comp-team-1)",
  "var(--comp-team-2)",
  "var(--comp-team-3)",
  "var(--comp-team-4)",
] as const;

/** Stable, deterministic team-id -> palette index (no crypto needed here). */
function paletteIndexFor(seed: string): number {
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return hash % TEAM_PALETTE.length;
}

function initialsFor(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

const HEX_VALID_COLOR = /^#[0-9a-fA-F]{3,8}$/;

type HexBadgeSize = "sm" | "md" | "lg";

const SIZE_CLASS: Record<HexBadgeSize, string> = {
  sm: "h-8 w-8 text-[10px]",
  md: "h-11 w-11 text-xs",
  lg: "h-16 w-16 text-base",
};

type HexBadgeProps = {
  teamId: string;
  teamName: string;
  /** Team.color from the backend, if set and a valid hex value. */
  color?: string | null;
  size?: HexBadgeSize;
  className?: string;
};

export function HexBadge({
  teamId,
  teamName,
  color,
  size = "md",
  className,
}: HexBadgeProps) {
  const background =
    color && HEX_VALID_COLOR.test(color)
      ? color
      : TEAM_PALETTE[paletteIndexFor(teamId)];

  return (
    <div
      className={cn(
        "hex flex items-center justify-center shrink-0",
        SIZE_CLASS[size],
        className
      )}
      style={{ backgroundColor: background }}
      title={teamName}
    >
      <span className="font-comp-mono font-semibold text-comp-base">
        {initialsFor(teamName)}
      </span>
    </div>
  );
}
