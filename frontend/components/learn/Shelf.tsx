// components/learn/Shelf.tsx
//
// A row of tiles that scrolls sideways, like a streaming service's shelf.
// "See all" (optional) opens the full list for that shelf.

import { SectionHead } from "@/components/competition";
import type { LearnPack } from "@/lib/api/learn";

import { PackTile } from "./PackTile";

export function Shelf({
  label,
  packs,
  onSeeAll,
}: {
  label: string;
  packs: LearnPack[];
  onSeeAll?: () => void;
}) {
  if (packs.length === 0) return null;
  return (
    <section className="space-y-3">
      <div className="flex items-center gap-3">
        <SectionHead label={label} count={packs.length} className="flex-1" />
        {onSeeAll && (
          <button type="button" onClick={onSeeAll} className="text-xs text-comp-text-dim hover:text-comp-text">
            See all
          </button>
        )}
      </div>
      <div className="-mx-1 flex snap-x gap-3 overflow-x-auto px-1 pb-2">
        {packs.map((p) => (
          <PackTile key={p.id} pack={p} className="w-64 shrink-0 snap-start" />
        ))}
      </div>
    </section>
  );
}
