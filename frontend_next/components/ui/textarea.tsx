import * as React from "react";
import { cn } from "@/lib/utils";

export interface TextareaProps
  extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {}

const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, ...props }, ref) => {
    return (
      <textarea
        className={cn(
          `
          flex w-full 
          rounded-md 
          bg-fr-bg-alt
          px-3 py-2 
          text-sm text-fr-text
          placeholder:text-fr-text-muted

          border border-fr-border
          transition-all

          focus-visible:outline-none 
          focus-visible:ring-2 
          focus-visible:ring-fr-blue
          focus-visible:border-fr-blue

          disabled:cursor-not-allowed 
          disabled:opacity-50
          `,
          className
        )}
        ref={ref}
        {...props}
      />
    );
  }
);
Textarea.displayName = "Textarea";

export { Textarea };
