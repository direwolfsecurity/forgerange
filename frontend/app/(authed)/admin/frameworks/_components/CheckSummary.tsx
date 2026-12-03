"use client";

// What a check found: the version change, counts, and a sample of each
// kind of change. Load applies it.

import { useState } from "react";

import type { FrameworkSync, SyncSample } from "@/lib/api/frameworkCatalogs";
import { Button } from "@/components/ui/button";

const GROUPS: { key: "added" | "changed" | "retired" | "gone"; label: string }[] = [
  { key: "added", label: "New" },
  { key: "changed", label: "Changed" },
  { key: "retired", label: "Newly deprecated or revoked" },
  { key: "gone", label: "No longer in the catalog (kept, marked)" },
];

function Samples({ items, total }: { items: SyncSample[]; total: number }) {
  return (
    <ul className="mt-1 space-y-0.5 text-xs">
      {items.map((s) => (
        <li key={s.id}>
          <span className="font-comp-mono">{s.id}</span> {s.name}
          <span className="text-muted-foreground"> ({s.kind})</span>
        </li>
      ))}
      {total > items.length && <li className="text-muted-foreground">and {total - items.length} more</li>}
    </ul>
  );
}

export function CheckSummary({
  sync,
  canApply,
  busy,
  onApply,
}: {
  sync: FrameworkSync;
  canApply: boolean;
  busy: boolean;
  onApply: () => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const s = sync.summary;
  const nothing = !s.added && !s.changed && !s.gone;
  const checked = new Date(sync.created_at).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

  return (
    <div className="rounded-md border border-comp-signal/40 bg-comp-signal/5 px-3 py-2 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm">
          <span className="font-medium">
            {s.first_load ? `Ready to load ${s.version_to}` : `${s.version_from ?? "?"} → ${s.version_to}`}
          </span>
          <span className="text-muted-foreground">
            {" "}
            · checked {checked}
            {sync.by ? ` by ${sync.by}` : ""} · {sync.source === "upload" ? "from uploaded files" : "online"}
          </span>
        </p>
        {canApply && (
          <Button size="sm" onClick={onApply} disabled={busy}>
            {busy ? "Loading…" : nothing ? "Mark as checked" : s.first_load ? "Load it" : "Load the update"}
          </Button>
        )}
      </div>
      <p className="text-sm">
        {(s.items ?? 0).toLocaleString()} items, {(s.links ?? 0).toLocaleString()} links.{" "}
        {nothing ? (
          <span className="text-muted-foreground">Nothing has changed since the loaded version.</span>
        ) : (
          GROUPS.filter((g) => (s[g.key] ?? 0) > 0).map((g, i) => (
            <span key={g.key}>
              {i > 0 && " · "}
              <button type="button" className="underline-offset-2 hover:underline" onClick={() => setOpen(open === g.key ? null : g.key)}>
                {g.label}: {(s[g.key] ?? 0).toLocaleString()}
              </button>
            </span>
          ))
        )}
      </p>
      {open && s.samples && <Samples items={s.samples[open as keyof typeof s.samples] ?? []} total={s[open as "added"] ?? 0} />}
    </div>
  );
}
