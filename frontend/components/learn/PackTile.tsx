// components/learn/PackTile.tsx
//
// One Learn activity as a poster tile: a coloured art band for its type, the
// title, how long it takes, and where I am with it (not started, part done,
// best score). The whole tile is the link to play it.

import Link from "next/link";
import { BookOpen, Blocks, Layers, Network, Waypoints, type LucideIcon } from "lucide-react";

import { LEVEL_LABEL, itemCount, type LearnPack } from "@/lib/api/learn";
import { isNew, status, typeLabel } from "@/lib/learn/browse";
import { cn } from "@/lib/utils";

/** Art for each pack type. A new type gets the default until it has its own. */
const TYPE_ART: Record<string, { icon: LucideIcon; color: string }> = {
  flashcards: { icon: Layers, color: "var(--comp-telemetry)" },
  pcap: { icon: Network, color: "var(--comp-team-2)" },
  netmap: { icon: Waypoints, color: "var(--comp-team-3)" },
  packets: { icon: Blocks, color: "var(--comp-team-1)" },
};
const DEFAULT_ART = { icon: BookOpen, color: "var(--comp-team-3)" };

export function typeArt(type: string) {
  return TYPE_ART[type] ?? DEFAULT_ART;
}

function action(p: LearnPack): string {
  const s = status(p);
  if (s === "open") return "Continue";
  if (s === "done") return "Play again";
  return "Start";
}

export function PackTile({ pack, className }: { pack: LearnPack; className?: string }) {
  const art = typeArt(pack.type);
  const Icon = art.icon;
  const s = status(pack);
  const part = s === "open" && pack.mine.open_total > 0 ? pack.mine.open_seen / pack.mine.open_total : null;

  return (
    <Link
      href={`/learn/${pack.id}`}
      className={cn(
        "group flex flex-col overflow-hidden rounded-sm border border-comp-line bg-comp-panel",
        "transition hover:-translate-y-0.5 hover:border-comp-line-strong focus-visible:outline-2 focus-visible:outline-comp-telemetry",
        className,
      )}
    >
      {/* Art band */}
      <div
        className="relative flex aspect-[16/8] items-center justify-center"
        style={{
          background: `linear-gradient(135deg, color-mix(in srgb, ${art.color} 38%, var(--comp-panel)) 0%, var(--comp-panel-alt) 85%)`,
        }}
      >
        <Icon className="h-10 w-10 opacity-80 transition group-hover:scale-110" style={{ color: art.color }} aria-hidden />
        <span className="absolute left-2 top-2 font-comp-mono text-[10px] uppercase tracking-[0.18em] text-comp-text">
          {typeLabel(pack.type)}
        </span>
        {isNew(pack) && (
          <span className="absolute right-2 top-2 rounded-sm border border-comp-telemetry bg-comp-base/80 px-1.5 py-0.5 font-comp-mono text-[10px] uppercase tracking-widest text-comp-telemetry">
            New
          </span>
        )}
        {s === "done" && (
          <span className="absolute bottom-2 right-2 rounded-sm bg-comp-base/80 px-1.5 py-0.5 font-comp-mono text-xs text-comp-text">
            Best {pack.mine.best}%
          </span>
        )}
        {part !== null && (
          <div className="absolute inset-x-0 bottom-0 h-1 bg-comp-base/70" aria-label={`${Math.round(part * 100)}% done`}>
            <div className="h-full bg-comp-telemetry" style={{ width: `${Math.max(4, part * 100)}%` }} />
          </div>
        )}
      </div>

      {/* Words */}
      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <h3 className="font-semibold leading-snug text-comp-text">{pack.title}</h3>
        {pack.publisher && <p className="-mt-1 text-xs text-comp-text-faint">{pack.publisher}</p>}
        <p className="line-clamp-2 text-sm text-comp-text-dim">{pack.summary}</p>
        <p className="mt-auto pt-1 text-xs text-comp-text-faint">
          {itemCount(pack.type, pack.items)} · {pack.minutes} min · {LEVEL_LABEL[pack.level] ?? pack.level}
        </p>
        <div className="flex items-center justify-between gap-2 pt-1">
          <span className="text-xs text-comp-text-dim">
            {s === "open"
              ? `In progress · ${pack.mine.open_seen} of ${pack.mine.open_total}`
              : s === "done"
                ? `Last ${pack.mine.latest}% · ${pack.mine.tries} ${pack.mine.tries === 1 ? "try" : "tries"}`
                : "Not tried yet"}
          </span>
          <span className="rounded-sm border border-comp-line-strong px-2.5 py-1 text-xs text-comp-text group-hover:bg-comp-panel-alt">
            {action(pack)}
          </span>
        </div>
      </div>
    </Link>
  );
}
