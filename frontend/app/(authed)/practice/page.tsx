"use client";

// Practice: hands-on labs on real machines. Each lab gives you a Kali box and one or more targets on a
// private network for a set time. Pick a lab, pick your level (Novice to Expert), and play.
// Labs come from the labs repo through the Content library, like Learn activities.

import { useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";

import { api } from "@/lib/api";
import type { PracticeLab } from "@/lib/api/practice";
import { LabTile } from "@/components/practice/LabTile";

export default function PracticePage() {
  const [labs, setLabs] = useState<PracticeLab[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    api
      .listPracticeLabs()
      .then((l) => setLabs(l ?? []))
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load labs"));
  }, []);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return labs ?? [];
    return (labs ?? []).filter((l) =>
      [l.title, l.summary, ...l.tags].some((text) => text.toLowerCase().includes(q)),
    );
  }, [labs, query]);

  return (
    <div className="space-y-6 p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Practice</h1>
          <p className="mt-1 max-w-2xl text-sm text-comp-text-dim">
            Hands-on labs on real machines: your own Kali box and a target on a private network. Pick your level, from
            Novice (every command given) to Expert (just the goal). Short activities are under Learn; events are under
            Compete.
          </p>
        </div>
        <label className="relative w-full sm:w-72">
          <span className="sr-only">Search labs</span>
          <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-comp-text-faint" aria-hidden />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search titles and topics"
            className="w-full rounded-sm border border-comp-line bg-comp-panel py-2 pl-8 pr-3 text-sm placeholder:text-comp-text-faint focus:border-comp-line-strong focus:outline-none"
          />
        </label>
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}
      {labs === null && !error && <p className="text-sm text-comp-text-dim">Loading…</p>}
      {labs?.length === 0 && (
        <p className="text-sm text-comp-text-dim">No labs yet. Your teacher adds them in the Content library.</p>
      )}
      {labs && labs.length > 0 && shown.length === 0 && (
        <p className="text-sm text-comp-text-dim">Nothing matches. Try another search.</p>
      )}
      {shown.length > 0 && (
        <div className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(15rem,1fr))]">
          {shown.map((l) => (
            <LabTile key={l.id} lab={l} />
          ))}
        </div>
      )}
    </div>
  );
}
