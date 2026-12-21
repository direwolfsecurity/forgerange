"use client";

import * as React from "react";

import {
  Select as BaseSelect,
  SelectTrigger as BaseTrigger,
  SelectContent as BaseContent,
  SelectItem as BaseItem,
  // ❗ DO NOT IMPORT SelectValue — we will NOT re-export it
} from "@/components/ui/select-base";

import { cn } from "@/lib/utils";

/* ============================================================
   EXPORT ROOT SELECT
   ============================================================ */
export const Select = BaseSelect;

/* ============================================================
   TRIGGER
   ============================================================ */
export const SelectTrigger = React.forwardRef<
  React.ElementRef<typeof BaseTrigger>,
  React.ComponentPropsWithoutRef<typeof BaseTrigger>
>(({ className, ...props }, ref) => (
  <BaseTrigger
    ref={ref}
    className={cn(
      `
      flex h-9 w-full items-center justify-between
      rounded-md
      bg-fr-bg-alt px-3 py-1
      text-sm text-fr-text

      border border-fr-border
      placeholder:text-fr-text-muted

      focus-visible:outline-none
      focus-visible:ring-2
      focus-visible:ring-fr-blue
      focus-visible:border-fr-blue

      disabled:opacity-50 disabled:cursor-not-allowed
      `,
      className
    )}
    {...props}
  />
));
SelectTrigger.displayName = "SelectTrigger";

/* ============================================================
   CONTENT
   ============================================================ */
export const SelectContent = React.forwardRef<
  React.ElementRef<typeof BaseContent>,
  React.ComponentPropsWithoutRef<typeof BaseContent>
>(({ className, ...props }, ref) => (
  <BaseContent
    ref={ref}
    className={cn(
      // Solid background: the fr-* colours have no Tailwind token, so
      // bg-fr-card drew nothing and the fields below showed through the list.
      "bg-popover text-popover-foreground border border-border shadow-md rounded-md",
      className
    )}
    {...props}
  />
));
SelectContent.displayName = "SelectContent";

/* ============================================================
   ITEM
   ============================================================ */
export const SelectItem = React.forwardRef<
  React.ElementRef<typeof BaseItem>,
  React.ComponentPropsWithoutRef<typeof BaseItem>
>(({ className, ...props }, ref) => (
  <BaseItem
    ref={ref}
    className={cn(
      "cursor-pointer rounded-sm px-3 py-1 hover:bg-accent hover:text-accent-foreground data-[state=checked]:font-medium",
      className
    )}
    {...props}
  />
));
SelectItem.displayName = "SelectItem";
