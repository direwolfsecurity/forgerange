"use client";

// Small sort and filter controls shared by the Learn page and the Content library.

import { cn } from "@/lib/utils";

export function Chips({
  label,
  value,
  options,
  onChange,
  counts,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (v: string) => void;
  /** Optional: a number after each option ("New 3"). */
  counts?: Record<string, number>;
}) {
  return (
    <div className="flex items-center gap-2" role="group" aria-label={label}>
      <span className="text-xs text-comp-text-faint">{label}</span>
      <div className="flex gap-1">
        {Object.entries(options).map(([k, text]) => (
          <button
            key={k}
            type="button"
            onClick={() => onChange(k)}
            aria-pressed={value === k}
            className={cn(
              "rounded-sm border px-2 py-1 text-xs transition",
              value === k
                ? "border-comp-line-strong bg-comp-panel-alt text-comp-text"
                : "border-transparent text-comp-text-dim hover:text-comp-text",
            )}
          >
            {text}
            {counts && <span className="ml-1.5 font-comp-mono text-comp-text-faint">{counts[k] ?? 0}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

export function Select({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  onChange: (v: string) => void;
}) {
  return (
    <label className="flex items-center gap-2">
      <span className="text-xs text-comp-text-faint">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-sm border border-comp-line bg-comp-panel px-2 py-1 text-xs text-comp-text focus:border-comp-line-strong focus:outline-none"
      >
        {Object.entries(options).map(([k, text]) => (
          <option key={k} value={k}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}
