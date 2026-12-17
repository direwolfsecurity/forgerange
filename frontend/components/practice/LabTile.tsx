// components/practice/LabTile.tsx
//
// One Practice lab as a poster tile, in the same style as the Learn tiles:
// art band, title, publisher, summary, and what it takes (tasks, points, time).
// Once the student has finished a try, the tile also shows their score and
// when they played, so they can see which labs they have done.

import Link from "next/link";
import { CircleCheck, Terminal } from "lucide-react";

import { LEVEL_LABEL } from "@/lib/api/learn";
import type { PracticeLab } from "@/lib/api/practice";
import { cn } from "@/lib/utils";

const ART_COLOR = "var(--comp-team-1)";

const WHEN = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

function Played({ lab }: { lab: PracticeLab }) {
  const p = lab.played;
  if (!p) return null;
  return (
    <div className="mt-1 rounded-sm border border-comp-line-strong bg-comp-panel-alt px-2 py-1.5 text-xs text-comp-text">
      <p className="flex items-center gap-1.5 font-medium">
        <CircleCheck className="h-3.5 w-3.5 text-comp-telemetry" aria-hidden />
        Played · {p.last_score} / {lab.total_points} points
      </p>
      <p className="text-comp-text-dim">
        {WHEN.format(new Date(p.last_played_at))} · {p.last_level_name}
        {p.tries > 1 && ` · best ${p.best_score} in ${p.tries} tries`}
      </p>
    </div>
  );
}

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
        <Played lab={lab} />
        <div className="flex justify-end pt-1">
          <span className="rounded-sm border border-comp-line-strong px-2.5 py-1 text-xs text-comp-text group-hover:bg-comp-panel-alt">
            {lab.played ? "Play again" : "Open"}
          </span>
        </div>
      </div>
    </Link>
  );
}
