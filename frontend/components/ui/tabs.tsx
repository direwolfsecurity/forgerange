"use client";

import * as React from "react";
import * as TabsPrimitive from "@radix-ui/react-tabs";
import { cn } from "@/lib/utils";

/* ============================================================
   TABS ROOT
   ============================================================ */
const Tabs = TabsPrimitive.Root;

/* ============================================================
   LIST (tab bar)
   ============================================================ */
const TabsList = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.List>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.List>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.List
    ref={ref}
    className={cn(
      `
      inline-flex items-center
      rounded-lg 
      bg-fr-bg-alt/60 
      border border-fr-border
      p-1
      shadow-fr-soft
      backdrop-blur-sm
      `,
      className
    )}
    {...props}
  />
));
TabsList.displayName = TabsPrimitive.List.displayName;

/* ============================================================
   TRIGGER (individual tab)
   ============================================================ */
const TabsTrigger = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Trigger>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.Trigger
    ref={ref}
    className={cn(
      `
      relative flex items-center justify-center
      h-9 px-4 
      rounded-md text-sm font-medium
      text-fr-text-muted
      transition-all

      hover:text-fr-text
      hover:bg-fr-bg-alt/40

      /* Active state */
      data-[state=active]:text-fr-text
      data-[state=active]:bg-fr-gradient
      data-[state=active]:text-slate-950

      focus-visible:outline-none
      focus-visible:ring-2
      focus-visible:ring-fr-blue

      disabled:opacity-50 disabled:cursor-not-allowed
      `,
      className
    )}
    {...props}
  />
));
TabsTrigger.displayName = TabsPrimitive.Trigger.displayName;

/* ============================================================
   HEX ACCENT (optional)
   ============================================================ */
/* You can wrap active tabs with this hex accent by applying a class:
   <TabsTrigger className="fr-tab-hex">...</TabsTrigger>
*/

const hexStyles = `
.fr-tab-hex[data-state="active"]::after {
  content: "";
  position: absolute;
  inset: -3px;
  clip-path: polygon(
    25% 0%,
    75% 0%,
    100% 50%,
    75% 100%,
    25% 100%,
    0% 50%
  );
  background: var(--fr-gradient);
  opacity: 0.35;
  z-index: -1;
}
`;

/* Add style tag for hex accent automatically */
if (typeof document !== "undefined") {
  const style = document.createElement("style");
  style.innerHTML = hexStyles;
  document.head.appendChild(style);
}

/* ============================================================
   CONTENT
   ============================================================ */
const TabsContent = React.forwardRef<
  React.ElementRef<typeof TabsPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Content>
>(({ className, ...props }, ref) => (
  <TabsPrimitive.Content
    ref={ref}
    className={cn(
      `
      mt-4
      outline-none
      `,
      className
    )}
    {...props}
  />
));
TabsContent.displayName = TabsPrimitive.Content.displayName;

export { Tabs, TabsList, TabsTrigger, TabsContent };
