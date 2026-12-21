"use client";

// Class > Progress (menu plan, Tim 2026-12-18): one page with tabs.
//   Learn: each student against each Learn activity.
//   Tiers: each team on one path (the tier ladder), picked from a list.
//   Event history: every ended defense event, as frozen at End.
// The tab and path are kept in the address (?tab=tiers&path=...), so a
// link or a refresh opens the same view.

import { Suspense, useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { api } from "@/lib/api";
import type { PathSummary } from "@/lib/api/paths";
import { LearnProgress } from "@/components/progress/LearnProgress";
import { TierProgress } from "@/components/progress/TierProgress";
import { EventHistory } from "@/components/progress/EventHistory";

type Tab = "learn" | "tiers" | "events";

const TABS: { id: Tab; label: string }[] = [
  { id: "learn", label: "Learn" },
  { id: "tiers", label: "Tiers" },
  { id: "events", label: "Event history" },
];

function TiersTab({ pathId, onPick }: { pathId: string; onPick: (id: string) => void }) {
  const [paths, setPaths] = useState<PathSummary[] | null>(null);

  useEffect(() => {
    api
      .listPaths()
      .then((p) => setPaths((p ?? []).filter((x) => x.unit === "team")))
      .catch(() => setPaths([]));
  }, []);

  // No path picked yet: open the first active one.
  useEffect(() => {
    if (pathId || !paths || paths.length === 0) return;
    const first = paths.find((p) => p.active) ?? paths[0];
    onPick(first.id);
  }, [pathId, paths, onPick]);

  if (paths === null) return <p className="text-sm text-muted-foreground">Loading…</p>;
  if (paths.length === 0) {
    return <p className="text-sm text-muted-foreground">No team paths yet. Load one on the Paths page.</p>;
  }

  return (
    <div className="space-y-4">
      {paths.length > 1 && (
        <select
          className="h-9 rounded-md border bg-background px-2 text-sm"
          value={pathId}
          onChange={(e) => onPick(e.target.value)}
        >
          {paths.map((p) => (
            <option key={p.id} value={p.id}>
              {p.title}
              {p.active ? "" : " (not active)"}
            </option>
          ))}
        </select>
      )}
      {pathId && <TierProgress key={pathId} pathId={pathId} embedded />}
    </div>
  );
}

function ProgressTabs() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const asked = params.get("tab");
  const tab: Tab = asked === "tiers" || asked === "events" ? asked : "learn";
  const pathId = params.get("path") ?? "";

  function go(next: Tab, nextPath = pathId) {
    const q = new URLSearchParams();
    if (next === "tiers") {
      q.set("tab", "tiers");
      if (nextPath) q.set("path", nextPath);
    } else if (next === "events") {
      q.set("tab", "events");
    }
    const s = q.toString();
    router.replace(s ? `${pathname}?${s}` : pathname);
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Progress</h1>
        <div role="tablist" className="mt-4 flex gap-1 border-b border-border">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => go(t.id)}
              className={
                "px-4 py-2 text-sm -mb-px border-b-2 " +
                (tab === t.id
                  ? "border-comp-signal text-foreground font-medium"
                  : "border-transparent text-muted-foreground hover:text-foreground")
              }
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>
      {tab === "learn" && <LearnProgress />}
      {tab === "tiers" && <TiersTab pathId={pathId} onPick={(id) => go("tiers", id)} />}
      {tab === "events" && <EventHistory />}
    </div>
  );
}

// useSearchParams needs a Suspense boundary in the app router.
export default function ProgressPage() {
  return (
    <Suspense fallback={<p className="p-6 text-sm text-muted-foreground">Loading…</p>}>
      <ProgressTabs />
    </Suspense>
  );
}
