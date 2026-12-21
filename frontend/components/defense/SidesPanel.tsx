"use client";

// White cell: pick each team's side (blue defends, red attacks) and give red
// teams their beacon tokens. A red player puts a token in dw-beacon on a box
// they have taken; it then earns points every round the beacon keeps calling.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { RedAgent, TeamSide } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function SidesPanel({ eventId }: { eventId: string }) {
  const [sides, setSides] = useState<TeamSide[]>([]);
  const [agents, setAgents] = useState<RedAgent[]>([]);
  const [handle, setHandle] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, a] = await Promise.all([api.listSides(eventId), api.listRedAgents(eventId)]);
      setSides(s);
      setAgents(a);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load sides");
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function flip(team: TeamSide, side: "blue" | "red") {
    setBusy(true);
    setError(null);
    try {
      await api.setSide(eventId, team.team_id, side);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change the side");
    } finally {
      setBusy(false);
    }
  }

  async function addAgent(teamId: string) {
    const name = (handle[teamId] || "").trim();
    if (!name) return;
    setBusy(true);
    setError(null);
    try {
      await api.addRedAgent(eventId, { red_team_id: teamId, handle: name });
      setHandle((h) => ({ ...h, [teamId]: "" }));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not make the token");
    } finally {
      setBusy(false);
    }
  }

  async function removeAgent(id: string) {
    setBusy(true);
    try {
      await api.deleteRedAgent(eventId, id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove the token");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-destructive">{error}</p>}
      <p className="text-sm text-comp-text-dim">
        Blue teams defend their company and are scored by the checker. Red teams attack and earn what blue loses.
        Give a red team a token for each player; they put it in <span className="font-comp-mono">dw-beacon</span> on a
        box they have taken.
      </p>

      <div className="space-y-3">
        {sides.map((t) => (
          <div key={t.team_id} className="rounded border border-comp-line p-3">
            <div className="flex items-center justify-between">
              <span className="font-medium text-comp-text">{t.name}</span>
              <div className="flex gap-1">
                <Button size="sm" variant={t.side === "blue" ? "default" : "outline"} disabled={busy}
                  onClick={() => void flip(t, "blue")}>
                  Blue
                </Button>
                <Button size="sm" variant={t.side === "red" ? "default" : "outline"} disabled={busy}
                  onClick={() => void flip(t, "red")}>
                  Red
                </Button>
              </div>
            </div>

            {t.side === "red" && (
              <div className="mt-3 space-y-2 border-t border-comp-line pt-3">
                {agents.filter((a) => a.red_team_id === t.team_id).map((a) => (
                  <div key={a.id} className="flex items-center justify-between gap-2 text-sm">
                    <span>
                      <span className="font-medium">{a.handle}</span>{" "}
                      <span className="font-comp-mono text-comp-text-dim">{a.token}</span>
                      {a.boxes > 0 && (
                        <span className="ml-2 text-xs text-comp-text-dim">
                          {a.owned}/{a.boxes} box{a.boxes === 1 ? "" : "es"} owned
                        </span>
                      )}
                    </span>
                    <Button size="sm" variant="ghost" disabled={busy} onClick={() => void removeAgent(a.id)}>
                      Remove
                    </Button>
                  </div>
                ))}
                <div className="flex gap-2">
                  <Input placeholder="player handle (e.g. viper)" value={handle[t.team_id] || ""}
                    onChange={(e) => setHandle((h) => ({ ...h, [t.team_id]: e.target.value }))} />
                  <Button size="sm" disabled={busy || !(handle[t.team_id] || "").trim()}
                    onClick={() => void addAgent(t.team_id)}>
                    Make token
                  </Button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
