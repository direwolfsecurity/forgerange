"use client";

import * as React from "react";
import {
  Dialog as BaseDialog,
  DialogTrigger,
  DialogClose,
  DialogTitle as BaseTitle,
  DialogDescription as BaseDescription,
  DialogHeader as BaseHeader,
  DialogFooter as BaseFooter,
  DialogContent as BaseContent,
  DialogOverlay as BaseOverlay,
} from "@/components/ui/dialog-base";

import { cn } from "@/lib/utils";

/* Root */
export const Dialog = BaseDialog;
export const DialogTriggerFR = DialogTrigger;
export const DialogCloseFR = DialogClose;

/* ============================================================
   OVERLAY
   ============================================================ */
export const DialogOverlay = React.forwardRef<
  React.ElementRef<typeof BaseOverlay>,
  React.ComponentPropsWithoutRef<typeof BaseOverlay>
>(({ className, ...props }, ref) => (
  <BaseOverlay
    ref={ref}
    className={cn(
      `
      fixed inset-0
      bg-black/60 backdrop-blur-sm
      data-[state=open]:animate-in
      data-[state=open]:fade-in-0
      data-[state=closed]:animate-out
      data-[state=closed]:fade-out-0
      `,
      className
    )}
    {...props}
  />
));
DialogOverlay.displayName = "DialogOverlay";

/* ============================================================
   CONTENT
   ============================================================ */
export const DialogContent = React.forwardRef<
  React.ElementRef<typeof BaseContent>,
  React.ComponentPropsWithoutRef<typeof BaseContent>
>(({ className, ...props }, ref) => (
  <BaseContent
    ref={ref}
    className={cn(
      `
      fixed left-[50%] top-[50%]
      z-50 grid 
      w-full max-w-lg 
      translate-x-[-50%] translate-y-[-50%]
      gap-4 
      rounded-xl

      bg-fr-card/90 backdrop-blur-lg
      border border-fr-border
      shadow-fr-soft

      p-6

      data-[state=open]:animate-in
      data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95
      data-[state=closed]:animate-out
      data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95
      `,
      className
    )}
    {...props}
  />
));
DialogContent.displayName = "DialogContent";

/* ============================================================
   HEADER
   ============================================================ */
export const DialogHeader = React.forwardRef<
  React.ElementRef<typeof BaseHeader>,
  React.ComponentPropsWithoutRef<typeof BaseHeader>
>(({ className, ...props }, ref) => (
  <BaseHeader
    ref={ref}
    className={cn(
      `
      flex flex-col space-y-1.5 
      text-left 
      border-b border-fr-border/60 
      pb-3
      `,
      className
    )}
    {...props}
  />
));
DialogHeader.displayName = "DialogHeader";

/* ============================================================
   TITLE
   ============================================================ */
export const DialogTitle = React.forwardRef<
  React.ElementRef<typeof BaseTitle>,
  React.ComponentPropsWithoutRef<typeof BaseTitle>
>(({ className, ...props }, ref) => (
  <BaseTitle
    ref={ref}
    className={cn(
      `
      text-lg font-semibold
      text-fr-text
      tracking-tight
      `,
      className
    )}
    {...props}
  />
));
DialogTitle.displayName = "DialogTitle";

/* ============================================================
   DESCRIPTION
   ============================================================ */
export const DialogDescription = React.forwardRef<
  React.ElementRef<typeof BaseDescription>,
  React.ComponentPropsWithoutRef<typeof BaseDescription>
>(({ className, ...props }, ref) => (
  <BaseDescription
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
DialogDescription.displayName = "DialogDescription";

/* ============================================================
   FOOTER
   ============================================================ */
export const DialogFooter = BaseFooter;
