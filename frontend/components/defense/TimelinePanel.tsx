"use client";

// One line of time per blue team: what the service checker found, what red
// did, red's beacons, the range sensor's IDS alerts, and the team's incident
// reports. The white cell sees any team, live; a team sees its own after the
// end. Colours: amber = something wrong, red = red's work, cyan = back up or
// matched (green is for territory only).

import { useCallback, useEffect, useMemo, useState } from "react";

import { api } from "@/lib/api";
import type { Timeline, TimelineEntry, TimelineKind, TimelineTone } from "@/lib/api/timeline";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const KINDS: { kind: TimelineKind; label: string }[] = [
  { kind: "service", label: "Services" },
  { kind: "red", label: "Red hits" },
  { kind: "beacon", label: "Beacons" },
  { kind: "alert", label: "IDS alerts" },
  { kind: "incident", label: "Reports" },
];

const KIND_WORD: Record<TimelineKind, string> = {
  service: "CHECK",
  red: "RED",
  beacon: "BEACON",
  alert: "IDS",
  incident: "REPORT",
};

const TONE: Record<TimelineTone, string> = {
  info: "border-comp-line text-comp-text-dim",
  warn: "border-comp-signal/50 text-comp-signal",
  bad: "border-destructive/60 text-destructive",
  good: "border-comp-telemetry/50 text-comp-telemetry",
};

function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });
}

function Line({ entry, byRef }: { entry: TimelineEntry; byRef: Map<string, TimelineEntry> }) {
  const proof = entry.links.map((id) => byRef.get(id)).filter((e): e is TimelineEntry => Boolean(e));
  return (
    <li className="grid grid-cols-[5.5rem_4.5rem_1fr] gap-2 items-baseline py-1 border-b border-comp-line/40">
      <span className="font-comp-mono text-xs text-comp-text-dim">{clock(entry.at)}</span>
      <span className={cn("rounded border px-1.5 text-center font-comp-mono text-[10px] tracking-wide", TONE[entry.tone])}>
        {KIND_WORD[entry.kind]}
      </span>
      <span className="text-sm">
        {entry.title}
        {entry.count > 1 && <span className="font-comp-mono text-xs text-comp-text-dim"> ×{entry.count}</span>}
        {entry.detail && <span className="block text-xs text-comp-text-dim">{entry.detail}</span>}
        {proof.map((p) => (
          <span key={p.ref_id} className="block text-xs text-comp-telemetry">
            Matches {KIND_WORD[p.kind].toLowerCase()} at {clock(p.at)}: {p.title}
          </span>
        ))}
      </span>
    </li>
  );
}

export function TimelinePanel({ eventId, live = false }: { eventId: string; live?: boolean }) {
  const [teamId, setTeamId] = useState<string | undefined>(undefined);
  const [data, setData] = useState<Timeline | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hidden, setHidden] = useState<Set<TimelineKind>>(new Set());
  const [pulling, setPulling] = useState(false);

  const load = useCallback(async () => {
    try {
      const t = await api.getTimeline(eventId, teamId);
      setData(t);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the timeline");
    }
  }, [eventId, teamId]);

  useEffect(() => {
    void load();
    if (!live) return;
    const timer = window.setInterval(() => void load(), 60_000);
    return () => window.clearInterval(timer);
  }, [load, live]);

  const byRef = useMemo(() => {
    const map = new Map<string, TimelineEntry>();
    for (const e of data?.entries ?? []) if (e.ref_id) map.set(e.ref_id, e);
    return map;
  }, [data]);

  async function pullNow() {
    setPulling(true);
    try {
      await api.pullSensor(eventId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not ask the range sensor");
    } finally {
      setPulling(false);
    }
  }

  function toggle(kind: TimelineKind) {
    setHidden((old) => {
      const next = new Set(old);
      if (next.has(kind)) next.delete(kind);
      else next.add(kind);
      return next;
    });
  }

  if (error && !data) return <p className="text-sm text-comp-text-dim">{error}</p>;
  if (!data) return <p className="text-sm text-comp-text-dim">Loading the timeline…</p>;

  const shown = data.entries.filter((e) => !hidden.has(e.kind));
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {data.teams.length > 1 && (
          <select
            value={data.team_id}
            onChange={(e) => setTeamId(e.target.value)}
            className="rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text"
            aria-label="Team"
          >
            {data.teams.map((t) => (
              <option key={t.id} value={t.id}>{t.name}</option>
            ))}
          </select>
        )}
        {KINDS.map(({ kind, label }) => (
          <label key={kind} className="flex items-center gap-1 text-xs text-comp-text-dim">
            <input type="checkbox" checked={!hidden.has(kind)} onChange={() => toggle(kind)} />
            {label}
          </label>
        ))}
        {data.manager && data.sensor.configured && (
          <Button size="sm" variant="outline" disabled={pulling} onClick={() => void pullNow()} className="ml-auto">
            {pulling ? "Asking the sensor…" : "Get new alerts"}
          </Button>
        )}
      </div>

      {data.manager && (
        <p className="text-xs text-comp-text-dim">
          {!data.sensor.configured
            ? "No range sensor is set up, so there are no IDS alerts here (checker, red and reports only)."
            : data.sensor.networks.length > 0
              ? `Range sensor watches ${data.sensor.networks.join(", ")}` +
                (data.sensor.pulled_until ? `, copied up to ${clock(data.sensor.pulled_until)}.` : ".")
              : "This team has no seat network, so the range sensor can't tell its traffic apart."}
          {data.sensor.error && <span className="block text-comp-signal">{data.sensor.error}</span>}
        </p>
      )}
      {error && <p className="text-xs text-destructive">{error}</p>}
      {data.cut && <p className="text-xs text-comp-signal">Only the newest 3,000 lines are shown.</p>}

      {shown.length === 0 ? (
        <p className="text-sm text-comp-text-dim">Nothing on {data.team_name}&apos;s timeline yet.</p>
      ) : (
        <ol className="max-h-[32rem] overflow-y-auto pr-1">
          {shown.map((e, i) => (
            <Line key={`${e.kind}-${e.ref_id ?? i}-${e.at}`} entry={e} byRef={byRef} />
          ))}
        </ol>
      )}
    </div>
  );
}
