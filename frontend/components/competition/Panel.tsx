// frontend/components/competition/Panel.tsx
//
// Tactical panel treatment for competition surfaces. Deliberately restrained
// vs. the admin side's rounded/glow "neon" Card — sharp-ish corners, flat
// fill, a single hairline border. No glow, no blur.

import * as React from "react";
import { cn } from "@/lib/utils";

type PanelProps = React.HTMLAttributes<HTMLDivElement> & {
  /** Slightly lighter fill, for panels nested inside another Panel. */
  alt?: boolean;
};

export const Panel = React.forwardRef<HTMLDivElement, PanelProps>(
  ({ alt = false, className, ...props }, ref) => (
    <div
      ref={ref}
      className={cn(
        "rounded-sm border",
        alt ? "bg-comp-panel-alt" : "bg-comp-panel",
        "border-comp-line",
        className
      )}
      {...props}
    />
  )
);
Panel.displayName = "Panel";

export function PanelHeader({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "flex items-center justify-between border-b border-comp-line px-4 py-3",
        className
      )}
      {...props}
    />
  );
}

export function PanelBody({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-4", className)} {...props} />;
}
