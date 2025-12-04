"use client";

import { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Plus } from "lucide-react";

type TableToolbarProps = {
  searchPlaceholder?: string;
  searchValue?: string;
  onSearchChange?: (value: string) => void;

  filters?: {
    label: string;
    value: string;
    options: { label: string; value: string }[];
    onChange: (value: string) => void;
  }[];

  addLabel?: string;
  onAdd?: () => void;

  children?: ReactNode; // optional custom right-side elements
};

export function TableToolbar({
  searchPlaceholder = "Search...",
  searchValue,
  onSearchChange,
  filters = [],
  addLabel = "Add New",
  onAdd,
  children,
}: TableToolbarProps) {
  return (
    <div
      className={cn(
        `
        flex flex-col md:flex-row items-start md:items-center 
        justify-between gap-4 mb-4
        bg-fr-bg-alt/60 
        border border-fr-border 
        rounded-xl 
        p-4 
        shadow-fr-soft 
        backdrop-blur-sm
        `
      )}
    >
      {/* --------------------------------------------- */}
      {/* LEFT SIDE: SEARCH + FILTERS */}
      {/* --------------------------------------------- */}
      <div className="flex flex-col sm:flex-row gap-4 items-stretch sm:items-center">
        {/* Search */}
        <Input
          placeholder={searchPlaceholder}
          value={searchValue}
          onChange={(e) => onSearchChange?.(e.target.value)}
          className="w-64"
        />

        {/* Filters */}
        {filters.map((filter) => (
          <div key={filter.label} className="w-48">
            <Select
              defaultValue={filter.value}
              onValueChange={(v) => filter.onChange(v)}
            >
              <SelectTrigger>
                {/* Show the label for the selected option or fallback */}
                <span className="text-fr-text">
                  {
                    filter.options.find((o) => o.value === filter.value)
                      ?.label ?? filter.label
                  }
                </span>
              </SelectTrigger>

              <SelectContent>
                {filter.options.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        ))}
      </div>

      {/* --------------------------------------------- */}
      {/* RIGHT SIDE: CUSTOM ACTIONS + ADD BUTTON */}
      {/* --------------------------------------------- */}
      <div className="flex items-center gap-2">
        {children}

        {onAdd && (
          <Button className="flex items-center gap-2" onClick={onAdd}>
            <Plus className="h-4 w-4" />
            {addLabel}
          </Button>
        )}
      </div>
    </div>
  );
}
