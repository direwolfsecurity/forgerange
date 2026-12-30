// Where an event is: being set up, live, or over. The defense clock moves it
// (Start, Pause, Resume and End on the Defense scoring page); nobody sets it here.

import type { EventPhase } from "@/lib/api/events";
import { cn } from "@/lib/utils";

const STEPS = ["Set up", "Live", "Debrief"];

function stepOf(phase: EventPhase | null | undefined): number {
  if (phase === "Active" || phase === "Pause") return 1;
  if (phase === "Reporting" || phase === "Archive") return 2;
  return 0;
}

export function PhaseStepper({ phase }: { phase: EventPhase | null | undefined }) {
  const now = stepOf(phase);
  return (
    <ol className="flex items-center gap-3 font-comp-mono text-[11px] uppercase tracking-wide">
      {STEPS.map((label, index) => (
        <li
          key={label}
          aria-current={index === now ? "step" : undefined}
          className={cn("flex items-center gap-3", index > 0 && "flex-1")}
        >
          {index > 0 && <span className="h-px flex-1 bg-comp-line-strong" aria-hidden="true" />}
          <span
            className={cn(
              "flex items-center gap-1.5 whitespace-nowrap",
              index === now ? "text-comp-signal" : index < now ? "text-comp-text" : "text-comp-text-faint",
            )}
          >
            <span aria-hidden="true">{index < now ? "✓" : index + 1}</span>
            {label}
            {index === now && phase === "Pause" && " (paused)"}
          </span>
        </li>
      ))}
    </ol>
  );
}
