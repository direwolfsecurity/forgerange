// frontend/components/ui/input.tsx
import * as React from "react";
import { cn } from "@/lib/utils";

// FIX: Replace empty interface with a type alias
export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type = "text", ...props }, ref) => {
    return (
      <input
        type={type}
        ref={ref}
        className={cn(
          `
          flex h-9 w-full 
          rounded-md 
          bg-fr-bg-alt 
          px-3 py-1 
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

Input.displayName = "Input";

export { Input };
