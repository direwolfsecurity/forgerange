"use client";

import * as React from "react";
import { cn } from "@/lib/utils";

/* ============================================================
   ROOT CARD
   ============================================================ */
const Card = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <div
    ref={ref}
    className={cn(
      `
      rounded-xl 
      bg-fr-card/80 
      border border-fr-border
      shadow-fr-soft
      backdrop-blur-sm
      transition-all
      `,
      className
    )}
    {...props}
  />
));
Card.displayName = "Card";

/* ============================================================
   HEADER
   ============================================================ */
const CardHeader = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <div
    ref={ref}
    className={cn(
      `
      flex flex-col gap-1 p-6 
      border-b border-fr-border/60
      `,
      className
    )}
    {...props}
  />
));
CardHeader.displayName = "CardHeader";

/* ============================================================
   TITLE
   ============================================================ */
const CardTitle = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLHeadingElement>
>(({ className, ...props }, ref) => (
  <h3
    ref={ref}
    className={cn(
      `
      text-lg font-semibold tracking-tight 
      text-fr-text
      `,
      className
    )}
    {...props}
  />
));
CardTitle.displayName = "CardTitle";

/* ============================================================
   DESCRIPTION
   ============================================================ */
const CardDescription = React.forwardRef<
  HTMLParagraphElement,
  React.HTMLAttributes<HTMLParagraphElement>
>(({ className, ...props }, ref) => (
  <p
    ref={ref}
    className={cn(
      `
      text-sm text-fr-text-muted
      `,
      className
    )}
    {...props}
  />
));
CardDescription.displayName = "CardDescription";

/* ============================================================
   CONTENT
   ============================================================ */
const CardContent = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <div
    ref={ref}
    className={cn(
      `
      p-6 pt-4
      text-fr-text
      `,
      className
    )}
    {...props}
  />
));
CardContent.displayName = "CardContent";

/* ============================================================
   FOOTER
   ============================================================ */
const CardFooter = React.forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement>
>(({ className, ...props }, ref) => (
  <div
    ref={ref}
    className={cn(
      `
      flex items-center p-6 pt-0 
      border-t border-fr-border/60
      `,
      className
    )}
    {...props}
  />
));
CardFooter.displayName = "CardFooter";

export {
  Card,
  CardHeader,
  CardFooter,
  CardTitle,
  CardDescription,
  CardContent,
};
