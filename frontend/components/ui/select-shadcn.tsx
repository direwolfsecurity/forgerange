// frontend/components/ui/select-shadcn.tsx
import * as React from "react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select-base";

export interface ForgeSelectOption {
  value: string;
  label: string;
}

export interface ForgeSelectProps
  extends React.ComponentPropsWithoutRef<typeof Select> {
  label?: string;
  placeholder?: string;
  options: ForgeSelectOption[];
}

/**
 * Shadcn-wrapped select with ForgeRange styling + typed options.
 */
export function ForgeSelectShadcn({
  label,
  placeholder,
  options,
  ...selectProps
}: ForgeSelectProps) {
  return (
    <div className="flex flex-col gap-1">
      {label && (
        <span className="text-xs font-medium text-fr-text-muted">{label}</span>
      )}
      <Select {...selectProps}>
        <SelectTrigger>
          <SelectValue placeholder={placeholder} />
        </SelectTrigger>
        <SelectContent>
          {options.map((opt) => (
            <SelectItem key={opt.value} value={opt.value}>
              {opt.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
