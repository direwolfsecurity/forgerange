// frontend/components/competition/StatusPill.tsx

import { cn } from "@/lib/utils";

type StatusPillVariant = "live" | "enrolling";

type StatusPillProps = {
  variant: StatusPillVariant;
  label?: string;
  className?: string;
};

const VARIANT_LABEL: Record<StatusPillVariant, string> = {
  live: "Live",
  enrolling: "Enrolling",
};

export function StatusPill({ variant, label, className }: StatusPillProps) {
  const isLive = variant === "live";

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5",
        "font-comp-mono text-[11px] tracking-wide uppercase",
        isLive
          ? "border-comp-signal/40 text-comp-signal"
          : "border-comp-telemetry/40 text-comp-telemetry",
        className
      )}
    >
      <span
        className={cn(
          "h-1.5 w-1.5 rounded-full",
          isLive ? "bg-comp-signal animate-pulse" : "bg-comp-telemetry"
        )}
        aria-hidden="true"
      />
      {label ?? VARIANT_LABEL[variant]}
    </span>
  );
}
