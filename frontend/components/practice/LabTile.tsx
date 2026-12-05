// components/practice/LabTile.tsx
//
// One Practice lab as a poster tile, in the same style as the Learn tiles:
// art band, title, publisher, summary, and what it takes (tasks, points, time).

import Link from "next/link";
import { Terminal } from "lucide-react";

import { LEVEL_LABEL } from "@/lib/api/learn";
import type { PracticeLab } from "@/lib/api/practice";
import { cn } from "@/lib/utils";

const ART_COLOR = "var(--comp-team-1)";

export function LabTile({ lab, className }: { lab: PracticeLab; className?: string }) {
  return (
    <Link
      href={`/practice/${lab.id}`}
      className={cn(
        "group flex flex-col overflow-hidden rounded-sm border border-comp-line bg-comp-panel",
        "transition hover:-translate-y-0.5 hover:border-comp-line-strong focus-visible:outline-2 focus-visible:outline-comp-telemetry",
        className,
      )}
    >
      <div
        className="relative flex aspect-[16/8] items-center justify-center"
        style={{
          background: `linear-gradient(135deg, color-mix(in srgb, ${ART_COLOR} 38%, var(--comp-panel)) 0%, var(--comp-panel-alt) 85%)`,
        }}
      >
        <Terminal className="h-10 w-10 opacity-80 transition group-hover:scale-110" style={{ color: ART_COLOR }} aria-hidden />
        <span className="absolute left-2 top-2 font-comp-mono text-[10px] uppercase tracking-[0.18em] text-comp-text">
          Lab · {lab.machines} machines
        </span>
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-3">
        <h3 className="font-semibold leading-snug text-comp-text">{lab.title}</h3>
        {lab.publisher && <p className="-mt-1 text-xs text-comp-text-faint">{lab.publisher}</p>}
        <p className="line-clamp-2 text-sm text-comp-text-dim">{lab.summary}</p>
        <p className="mt-auto pt-1 text-xs text-comp-text-faint">
          {lab.tasks} {lab.tasks === 1 ? "task" : "tasks"} · {lab.total_points} points · {lab.minutes} min ·{" "}
          {LEVEL_LABEL[lab.level] ?? lab.level}
        </p>
        <div className="flex justify-end pt-1">
          <span className="rounded-sm border border-comp-line-strong px-2.5 py-1 text-xs text-comp-text group-hover:bg-comp-panel-alt">
            Open
          </span>
        </div>
      </div>
    </Link>
  );
}
