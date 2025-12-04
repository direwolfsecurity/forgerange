// frontend/components/ui/textarea.tsx
import * as React from "react";
import { cn } from "@/lib/utils";

// FIX: Replace empty interface with a type alias
export type TextareaProps =
  React.TextareaHTMLAttributes<HTMLTextAreaElement>;

const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, ...props }, ref) => {
    return (
      <textarea
        ref={ref}
        className={cn(
          `
          flex w-full 
          rounded-md 
          bg-fr-bg-alt 
          px-3 py-2 
          text-sm text-fr-text
          placeholder:text-fr-text-muted
          border border-fr-border
          focus-visible:outline-none 
          focus-visible:ring-2 
          focus-visible:ring-fr-accent
          disabled:cursor-not-allowed 
          disabled:opacity-50
        `,
          className,
        )}
        {...props}
      />
    );
  }
);

Textarea.displayName = "Textarea";

export { Textarea };
