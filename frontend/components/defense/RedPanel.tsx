"use client";

// White cell: what red did to each team. Import the Caldera red ledger
// (ledger-export.py writes CSV or JSON), type in a hit by hand, and count or
// dismiss each one. A counted hit takes its points off the team.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Defense, RedFinding, RedImport, RedRow } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const FIELDS: (keyof RedRow)[] = [
  "time", "team", "operation", "target_host", "target_paw", "tactic", "technique_id", "technique_name",
  "ability", "command", "status", "result",
];

// A small CSV reader: quoted fields, doubled quotes, commas and new lines inside quotes.
function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (ch === '"') {
        quoted = false;
      } else {
        cell += ch;
      }
    } else if (ch === '"') {
      quoted = true;
    } else if (ch === ",") {
      row.push(cell);
      cell = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(cell);
      if (row.some((c) => c !== "")) rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += ch;
    }
  }
  row.push(cell);
  if (row.some((c) => c !== "")) rows.push(row);
  return rows;
}

function toRow(o: Record<string, unknown>): RedRow {
  const out = {} as RedRow;
  for (const f of FIELDS) out[f] = o[f] === undefined || o[f] === null ? "" : String(o[f]);
  return out;
}

export function readLedger(text: string): RedRow[] {
  const trimmed = text.trim();
  if (trimmed.startsWith("[")) {
    const data = JSON.parse(trimmed) as Record<string, unknown>[];
    return data.map(toRow);
  }
  const [head, ...body] = parseCsv(trimmed);
  if (!head) return [];
  return body.map((cells) => {
    const o: Record<string, string> = {};
    head.forEach((h, i) => (o[h.trim()] = cells[i] ?? ""));
    return toRow(o);
  });
}

export function RedPanel({ defense }: { defense: Defense }) {
  const eventId = defense.event_id;
  const [hits, setHits] = useState<RedFinding[]>([]);
  const [result, setResult] = useState<RedImport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [team, setTeam] = useState("");
  const [note, setNote] = useState("");
  const [technique, setTechnique] = useState("");

  const load = useCallback(async () => {
    try {
      setHits(await api.listRed(eventId));
    } catch {
      setHits([]);
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function upload(file: File) {
    setBusy(true);
    setError(null);
    try {
      const rows = readLedger(await file.text());
      setResult(await api.importRed(eventId, rows));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read that file");
    } finally {
      setBusy(false);
    }
  }

  async function addHit() {
    setBusy(true);
    setError(null);
    try {
      await api.addRed(eventId, { team_id: team, note: note.trim(), technique_id: technique.trim() });
      setNote("");
      setTechnique("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add it");
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(h: RedFinding, status: "counted" | "dismissed") {
    try {
      await api.updateRed(eventId, h.id, { status });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change it");
    }
  }

  const started = defense.state !== "setup";

  return (
    <div className="space-y-4">
      <p className="text-sm text-comp-text-dim">
        Each red hit that counts takes {defense.red_points} points off the team (change it per hit below). Captured flags show
        up here by themselves. The points are before the limits in section 6. Teams see
        only their total until the event ends.
      </p>
      {started ? (
        <div className="flex flex-wrap items-center gap-3">
          <Label htmlFor="ledger" className="text-sm">
            Import the red ledger (CSV or JSON from ledger-export.py)
          </Label>
          <input
            id="ledger"
            type="file"
            accept=".csv,.json,text/csv,application/json"
            disabled={busy}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void upload(f);
              e.target.value = "";
            }}
            className="text-sm"
          />
        </div>
      ) : (
        <p className="text-sm text-comp-text-faint">Start the event first: only red&apos;s actions during it count.</p>
      )}
      {result && (
        <p className="text-sm text-comp-text">
          {result.added} new hits · {result.already} already in · {result.not_a_hit} did not work ·{" "}
          {result.outside_event} outside the event
          {result.no_team.length > 0 && ` · no team found for ${result.no_team.join(", ")}`}
        </p>
      )}

      {started && (
        <div className="grid gap-2 sm:grid-cols-[12rem_8rem_1fr_auto] items-end">
          <select
            value={team}
            onChange={(e) => setTeam(e.target.value)}
            className="rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text"
            aria-label="Team"
          >
            <option value="">Team…</option>
            {defense.teams.map((t) => (
              <option key={t.team_id} value={t.team_id}>
                {t.name}
              </option>
            ))}
          </select>
          <Input placeholder="T1110" value={technique} onChange={(e) => setTechnique(e.target.value)} aria-label="ATT&CK id" />
          <Input placeholder="What red did" value={note} onChange={(e) => setNote(e.target.value)} aria-label="What red did" />
          <Button size="sm" disabled={busy || !team || note.trim().length < 3} onClick={() => void addHit()}>
            Add a hit
          </Button>
        </div>
      )}

      {error && <p className="text-sm text-destructive">{error}</p>}

      {hits.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-comp-text-dim">
              <tr>
                <th className="py-1 pr-3">When</th>
                <th className="py-1 pr-3">Team hit</th>
                <th className="py-1 pr-3">By red</th>
                <th className="py-1 pr-3">Technique</th>
                <th className="py-1 pr-3">Target</th>
                <th className="py-1 pr-3">Points</th>
                <th className="py-1" />
              </tr>
            </thead>
            <tbody>
              {hits.map((h) => (
                <tr key={h.id} className={`border-t border-comp-line ${h.status === "dismissed" ? "opacity-50" : ""}`}>
                  <td className="py-1 pr-3 whitespace-nowrap">{new Date(h.happened_at).toLocaleString()}</td>
                  <td className="py-1 pr-3">{h.team_name}</td>
                  <td className="py-1 pr-3">
                    {h.red_team_name || "—"}
                    <span className="ml-1 text-xs text-comp-text-dim">{h.source}</span>
                  </td>
                  <td className="py-1 pr-3">
                    <span className="font-comp-mono">{h.technique_id || "—"}</span> {h.technique_name || h.note}
                  </td>
                  <td className="py-1 pr-3 font-comp-mono">{h.target || "—"}</td>
                  <td className="py-1 pr-3 font-comp-mono">{h.status === "counted" ? `−${h.points}` : "0"}</td>
                  <td className="py-1 text-right whitespace-nowrap">
                    {h.status === "pending" ? (
                      <>
                        <Button size="sm" variant="ghost" onClick={() => void setStatus(h, "counted")}>
                          Sign off
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => void setStatus(h, "dismissed")}>
                          Turn down
                        </Button>
                      </>
                    ) : (
                      <Button size="sm" variant="ghost"
                        onClick={() => void setStatus(h, h.status === "counted" ? "dismissed" : "counted")}>
                        {h.status === "counted" ? "Dismiss" : "Count it"}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
