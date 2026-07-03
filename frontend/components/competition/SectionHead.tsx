// frontend/components/competition/SectionHead.tsx
//
// HUD-style section label: uppercase mono label + a thin rule + an optional
// trailing count. Used to introduce a block of competition-surface content
// (enrolled teams, dimensions, etc.) the way a HUD labels a readout.

import { cn } from "@/lib/utils";

type SectionHeadProps = {
  label: string;
  count?: number;
  className?: string;
};

export function SectionHead({ label, count, className }: SectionHeadProps) {
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <span className="font-comp-mono text-xs tracking-[0.2em] uppercase text-comp-text-dim whitespace-nowrap">
        {label}
      </span>
      <span className="h-px flex-1 bg-comp-line" aria-hidden="true" />
      {count !== undefined && (
        <span className="font-comp-mono text-xs text-comp-text-faint">
          {String(count).padStart(2, "0")}
        </span>
      )}
    </div>
  );
}
