// frontend_next/components/forge-identicon.tsx
"use client";

import { useMemo } from "react";
import {
  createForgeIdenticon,
  ForgeIdenticonVariant,
} from "@/lib/identicons";

type ForgeIdenticonProps = {
  seed: string; // user.id, team.id, etc.
  variant?: ForgeIdenticonVariant;
  accentColor?: string | null;
  className?: string;
};

export function ForgeIdenticon({
  seed,
  variant = "hexcell",
  accentColor,
  className = "",
}: ForgeIdenticonProps) {
  const svg = useMemo(
    () =>
      createForgeIdenticon(seed, variant, {
        accentColor: accentColor ?? undefined,
      }),
    [seed, variant, accentColor]
  );

  return (
    <div
      className={className}
      // eslint-disable-next-line react/no-danger
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
