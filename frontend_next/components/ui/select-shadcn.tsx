"use client";

import * as React from "react";
import {
  Select as SelectPrimitive,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select-shadcn";
import { cn } from "@/lib/utils";

export {
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
};

export interface SelectProps
  extends React.ComponentProps<typeof SelectPrimitive> {}

/* Wrapper component */
export const Select = SelectPrimitive;

/* Replace default shadcn styles */
export const FRSelectTrigger = React.forwardRef<
  React.ElementRef<typeof SelectTrigger>,
  React.ComponentPropsWithoutRef<typeof SelectTrigger>
>(({ className, ...props }, ref) => (
  <SelectTrigger
    ref={ref}
    className={cn(
      `
      flex h-9 w-full items-center 
      justify-between rounded-md 
      bg-fr-bg-alt px-3 py-1 
      text-sm text-fr-text

      border border-fr-border
      placeholder:text-fr-text-muted

      focus-visible:outline-none 
      focus-visible:ring-2 
      focus-visible:ring-fr-blue
      focus-visible:border-fr-blue

      disabled:opacity-50
      `,
      className
    )}
    {...props}
  />
));
FRSelectTrigger.displayName = SelectTrigger.displayName;

/* Content menu */
export const FRSelectContent = React.forwardRef<
  React.ElementRef<typeof SelectContent>,
  React.ComponentPropsWithoutRef<typeof SelectContent>
>(({ className, ...props }, ref) => (
  <SelectContent
    ref={ref}
    className={cn(
      `
      bg-fr-card text-fr-text 
      border border-fr-border 
      shadow-fr-soft
      rounded-md
      `,
      className
    )}
    {...props}
  />
));
FRSelectContent.displayName = SelectContent.displayName;

/* Item */
export const FRSelectItem = React.forwardRef<
  React.ElementRef<typeof SelectItem>,
  React.ComponentPropsWithoutRef<typeof SelectItem>
>(({ className, ...props }, ref) => (
  <SelectItem
    ref={ref}
    className={cn(
      `
      text-fr-text
      data-[state=checked]:bg-fr-bg-alt
      data-[state=checked]:text-fr-blue

      hover:bg-fr-bg-alt 
      hover:text-fr-blue

      cursor-pointer
      rounded-sm 
      px-3 py-1
      `,
      className
    )}
    {...props}
  />
));
FRSelectItem.displayName = SelectItem.displayName;
