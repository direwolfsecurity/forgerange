"use client";

import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

export type ForgeSelectOption = {
  label: string;
  value: string;
};

export type ForgeSelectProps = {
  value: string;
  onValueChange: (value: string) => void;
  items: ForgeSelectOption[];
  placeholder?: string;
  className?: string;
};

export function ForgeSelect({
  value,
  onValueChange,
  items,
  placeholder = "Select…",
  className,
}: ForgeSelectProps) {
  return (
    <Select value={value} onValueChange={onValueChange}>
      <SelectTrigger
        className={cn(
          "bg-fr-bg-alt border border-fr-border text-fr-text h-8 text-xs",
          className
        )}
      >
        {items.find((i) => i.value === value)?.label || placeholder}
      </SelectTrigger>

      <SelectContent className="bg-fr-card border border-fr-border text-fr-text text-sm">
        {items.map((item) => (
          <SelectItem key={item.value} value={item.value}>
            {item.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
