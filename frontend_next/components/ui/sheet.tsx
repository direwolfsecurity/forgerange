"use client";

import * as React from "react";
import {
  Sheet as BaseSheet,
  SheetTrigger as BaseTrigger,
  SheetClose as BaseClose,
  SheetContent as BaseContent,
  SheetHeader as BaseHeader,
  SheetFooter as BaseFooter,
  SheetTitle as BaseTitle,
  SheetDescription as BaseDescription,
} from "@/components/ui/sheet-base";

import { cn } from "@/lib/utils";

/* ============================================================
   ROOT
   ============================================================ */
export const Sheet = BaseSheet;

/* ============================================================
   TRIGGER
   ============================================================ */
export const SheetTrigger = BaseTrigger;

/* ============================================================
   CLOSE
   ============================================================ */
export const SheetClose = BaseClose;

/* ============================================================
   CONTENT (ForgeRange-themed)
   ============================================================ */
export const SheetContent = React.forwardRef<
  React.ElementRef<typeof BaseContent>,
  React.ComponentPropsWithoutRef<typeof BaseContent>
>(({ className, side = "right", ...props }, ref) => (
  <BaseContent
    ref={ref}
    side={side}
    className={cn(
      `
      bg-fr-card/90
      backdrop-blur-lg
      border-fr-border
      text-fr-text
      shadow-fr-soft

      data-[state=open]:animate-in
      data-[state=closed]:animate-out
      transition-all
      `,
      /* Side-specific overrides */
      side === "right" &&
        "border-l",
      side === "left" &&
        "border-r",
      side === "top" &&
        "border-b",
      side === "bottom" &&
        "border-t",

      className
    )}
    {...props}
  />
));
SheetContent.displayName = "SheetContent";

/* ============================================================
   HEADER / FOOTER / TITLE / DESCRIPTION
   ============================================================ */
export const SheetHeader = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <BaseHeader
    ref={ref}
    className={cn(
      `
      border-b border-fr-border/60
      mb-2 pb-3
      px-4
      text-fr-text
      `,
      className
    )}
    {...props}
  />
));
SheetHeader.displayName = "SheetHeader";

export const SheetFooter = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <BaseFooter
    ref={ref}
    className={cn(
      `
      mt-auto
      border-t border-fr-border/60
      pt-3 px-4
      `,
      className
    )}
    {...props}
  />
));
SheetFooter.displayName = "SheetFooter";

export const SheetTitle = React.forwardRef<
  React.ElementRef<typeof BaseTitle>,
  React.ComponentPropsWithoutRef<typeof BaseTitle>
>(({ className, ...props }, ref) => (
  <BaseTitle
    ref={ref}
    className={cn(
      `
      text-lg font-semibold
      text-fr-text
      `,
      className
    )}
    {...props}
  />
));
SheetTitle.displayName = "SheetTitle";

export const SheetDescription = React.forwardRef<
  React.ElementRef<typeof BaseDescription>,
  React.ComponentPropsWithoutRef<typeof BaseDescription>
>(({ className, ...props }, ref) => (
  <BaseDescription
    ref={ref}
    className={cn(
      `
      text-sm
      text-fr-text-muted
      `,
      className
    )}
    {...props}
  />
));
SheetDescription.displayName = "SheetDescription";
