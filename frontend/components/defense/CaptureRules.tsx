"use client";

// White cell: how captures score, and the two limits that protect blue teams.
// Scoring is fixed at the start; the limits can be tuned while the event runs.

import { useState } from "react";

import { api } from "@/lib/api";
import type { Defense } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const SELECT = "w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text disabled:opacity-60";

/** "100, 75, 50" -> [100, 75, 50], or null if any part isn't 0 to 100. */
function readTiers(text: string): number[] | null {
  const parts = text.split(/[,/\s]+/).filter(Boolean).map(Number);
  return parts.length > 0 && parts.every((n) => Number.isFinite(n) && n >= 0 && n <= 100) ? parts : null;
}

export function CaptureRules({ defense, onSaved }: { defense: Defense; onSaved: (d: Defense) => void }) {
  const [tiers, setTiers] = useState(defense.tier_percents.join(", "));
  const [after, setAfter] = useState(String(defense.tier_after_percent));
  const [captureBy, setCaptureBy] = useState(defense.capture_by);
  const [repeat, setRepeat] = useState(defense.repeat_pays);
  const [who, setWho] = useState(defense.who_submits);
  const [cap, setCap] = useState(defense.red_cap_percent === null ? "" : String(defense.red_cap_percent));
  const [floor, setFloor] = useState(defense.floor_at_zero);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  const inSetup = defense.state === "setup";
  const ended = defense.state === "ended";

  async function save() {
    const percents = readTiers(tiers);
    if (!percents) {
      setNote({ ok: false, text: "Percents are numbers from 0 to 100, like 100, 75, 50." });
      return;
    }
    setBusy(true);
    setNote(null);
    try {
      const saved = await api.setDefense(defense.event_id, {
        ...(inSetup
          ? {
              tier_percents: percents,
              tier_after_percent: Number(after) || 0,
              capture_by: captureBy,
              repeat_pays: repeat,
              who_submits: who,
            }
          : {}),
        red_cap_percent: cap.trim() === "" ? null : Number(cap),
        floor_at_zero: floor,
      });
      onSaved(saved);
      setNote({ ok: true, text: "Saved." });
    } catch (err) {
      setNote({ ok: false, text: err instanceof Error ? err.message : "Could not save" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div className="space-y-1">
          <Label htmlFor="cr-tiers">Percent for the 1st, 2nd, 3rd team…</Label>
          <Input id="cr-tiers" value={tiers} disabled={!inSetup} onChange={(e) => setTiers(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="cr-after">Percent for every team after that</Label>
          <Input id="cr-after" type="number" min={0} max={100} value={after} disabled={!inSetup}
                 onChange={(e) => setAfter(e.target.value)} />
          <p className="text-xs text-comp-text-faint">0 = logged, no points</p>
        </div>
        <div className="space-y-1">
          <Label htmlFor="cr-by">Who captures</Label>
          <select id="cr-by" className={SELECT} value={captureBy} disabled={!inSetup}
                  onChange={(e) => setCaptureBy(e.target.value as Defense["capture_by"])}>
            <option value="team">Each team once</option>
            <option value="player">Each player once</option>
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="cr-who">Who can submit</Label>
          <select id="cr-who" className={SELECT} value={who} disabled={!inSetup}
                  onChange={(e) => setWho(e.target.value as Defense["who_submits"])}>
            <option value="red">Red teams</option>
            <option value="any">Any team except the box&apos;s owner</option>
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="cr-repeat">Capturing the same thing again</Label>
          <select id="cr-repeat" className={SELECT} value={repeat ? "pays" : "logged"} disabled={!inSetup}
                  onChange={(e) => setRepeat(e.target.value === "pays")}>
            <option value="logged">Logged as &quot;still has access&quot;</option>
            <option value="pays">Pays again after each new flag</option>
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="cr-cap">Most blue can lose per round (%)</Label>
          <Input id="cr-cap" type="number" min={0} max={1000} value={cap} disabled={ended} placeholder="no limit"
                 onChange={(e) => setCap(e.target.value)} />
          <p className="text-xs text-comp-text-faint">
            Of the service points a team could earn that round. Empty = no limit.
          </p>
        </div>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={floor} disabled={ended} onChange={(e) => setFloor(e.target.checked)} />
        A blue team&apos;s total never goes below zero
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Button size="sm" onClick={() => void save()} disabled={busy || ended}>
          {busy ? "Saving…" : "Save the rules"}
        </Button>
        {!inSetup && !ended && (
          <span className="text-xs text-comp-text-faint">
            Capture scoring is locked now. You can still change the two limits; scores update right away.
          </span>
        )}
        {note && <span role="status" className={note.ok ? "text-sm" : "text-sm text-destructive"}>{note.text}</span>}
      </div>
    </div>
  );
}
