// frontend/components/competition/DimensionStrip.tsx
//
// PREVIEW ONLY. Live scoring/dimension data is Pillar 3 - this renders five
// static, inert placeholder bars so the event detail surface has the right
// shape without implying any real measurement is happening yet.

import { cn } from "@/lib/utils";

const PLACEHOLDER_DIMENSIONS = [
  "Detection",
  "Containment",
  "Eradication",
  "Recovery",
  "Reporting",
] as const;

type DimensionStripProps = {
  className?: string;
};

export function DimensionStrip({ className }: DimensionStripProps) {
  return (
    <div className={cn("space-y-2", className)}>
      {PLACEHOLDER_DIMENSIONS.map((label) => (
        <div key={label} className="flex items-center gap-3">
          <span className="font-comp-mono text-xs text-comp-text-dim w-28 shrink-0">
            {label}
          </span>
          <span className="h-1.5 flex-1 rounded-full bg-comp-line overflow-hidden">
            <span className="block h-full w-0 rounded-full bg-comp-line-strong" />
          </span>
        </div>
      ))}
      <p className="font-comp-mono text-[11px] text-comp-text-faint pt-1">
        Preview only — scoring not yet live
      </p>
    </div>
  );
}
