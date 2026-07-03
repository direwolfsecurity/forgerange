// frontend/components/competition/ActRail.tsx
//
// Five-act narrative rail. The backend's EventPhase has 7 values
// (PreReg, Reg, Prep, Active, Pause, Reporting, Archive) - this maps them
// down to 5 display "acts" for a cleaner narrative read. `phase` on the
// event stays the source of truth; this is a display simplification only,
// not a schema change. Flag if a different grouping is wanted.

import { cn } from "@/lib/utils";

export type EventPhase =
  | "PreReg"
  | "Reg"
  | "Prep"
  | "Active"
  | "Pause"
  | "Reporting"
  | "Archive";

type Act = {
  id: string;
  label: string;
  phases: EventPhase[];
};

const ACTS: Act[] = [
  { id: "registration", label: "Registration", phases: ["PreReg", "Reg"] },
  { id: "preparation", label: "Preparation", phases: ["Prep"] },
  { id: "live", label: "Live", phases: ["Active", "Pause"] },
  { id: "debrief", label: "Debrief", phases: ["Reporting"] },
  { id: "archive", label: "Archive", phases: ["Archive"] },
];

function actIndexForPhase(phase: EventPhase | null | undefined): number {
  if (!phase) return 0;
  const idx = ACTS.findIndex((act) => act.phases.includes(phase));
  return idx === -1 ? 0 : idx;
}

type ActRailProps = {
  phase: EventPhase | null | undefined;
  className?: string;
};

export function ActRail({ phase, className }: ActRailProps) {
  const currentIndex = actIndexForPhase(phase);

  return (
    <div className={cn("flex items-center", className)}>
      {ACTS.map((act, index) => {
        const isDone = index < currentIndex;
        const isNow = index === currentIndex;
        const isUpcoming = index > currentIndex;

        return (
          <div key={act.id} className="flex flex-1 items-center last:flex-none">
            <div className="flex flex-col items-center gap-1.5">
              <span
                className={cn(
                  "h-2.5 w-2.5 rounded-full border",
                  isDone && "bg-comp-hold border-comp-hold",
                  isNow && "bg-comp-signal border-comp-signal animate-pulse",
                  isUpcoming && "bg-transparent border-comp-line-strong"
                )}
                aria-hidden="true"
              />
              <span
                className={cn(
                  "font-comp-mono text-[11px] uppercase tracking-wide whitespace-nowrap",
                  isNow ? "text-comp-signal" : "text-comp-text-dim",
                  isUpcoming && "text-comp-text-faint"
                )}
              >
                {act.label}
              </span>
            </div>
            {index < ACTS.length - 1 && (
              <span
                className={cn(
                  "mx-2 h-px flex-1",
                  isDone ? "bg-comp-hold" : "bg-comp-line-strong"
                )}
                aria-hidden="true"
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
