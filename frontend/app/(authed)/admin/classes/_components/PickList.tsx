"use client";

// A searchable list of checkboxes, used to choose a class's people and teams.

import { useMemo, useState } from "react";

import { Input } from "@/components/ui/input";

export interface PickItem {
  id: string;
  label: string;
  note?: string | null;
}

export function PickList({
  items,
  chosen,
  onChange,
  placeholder = "Search…",
}: {
  items: PickItem[];
  chosen: Set<string>;
  onChange: (next: Set<string>) => void;
  placeholder?: string;
}) {
  const [q, setQ] = useState("");
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return needle ? items.filter((i) => i.label.toLowerCase().includes(needle)) : items;
  }, [items, q]);

  function toggle(id: string) {
    const next = new Set(chosen);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    onChange(next);
  }

  return (
    <div className="space-y-2">
      <Input value={q} placeholder={placeholder} onChange={(e) => setQ(e.target.value)} />
      <div className="max-h-72 overflow-y-auto rounded-md border divide-y">
        {shown.map((i) => (
          <label key={i.id} className="flex items-center gap-2 px-3 py-1.5 text-sm cursor-pointer">
            <input type="checkbox" checked={chosen.has(i.id)} onChange={() => toggle(i.id)} />
            <span>{i.label}</span>
            {i.note && <span className="ml-auto text-xs text-muted-foreground">{i.note}</span>}
          </label>
        ))}
        {shown.length === 0 && <p className="px-3 py-2 text-sm text-muted-foreground">Nothing matches.</p>}
      </div>
      <p className="text-xs text-muted-foreground">{chosen.size} chosen</p>
    </div>
  );
}
