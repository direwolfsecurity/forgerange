"use client";

// White cell: check services by DNS name (www.<team domain>) instead of by
// address. That tests the whole chain: the team's DNS, the registrar's
// delegation and the range resolver. Off = by address (the default).
// Each team's domain also goes to the checker for its DNS checks.

import { useState } from "react";

import { api } from "@/lib/api";
import type { Defense } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export function NamesSettings({ defense, onSaved }: { defense: Defense; onSaved: (d: Defense) => void }) {
  const [on, setOn] = useState(defense.score_by_name);
  const [domains, setDomains] = useState<Record<string, string>>(defense.team_domains);
  const [names, setNames] = useState<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    for (const k of Object.keys(defense.weights)) out[k] = defense.hostnames[k] ?? "";
    return out;
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.setDefense(defense.event_id, { score_by_name: on, team_domains: domains, hostnames: names }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <label className="flex items-center gap-2 text-sm text-comp-text">
        <input type="checkbox" checked={on} onChange={(e) => setOn(e.target.checked)} />
        Check services by DNS name, like www.kestrel.lab (a team without a domain stays on its address)
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        {defense.teams.map((t) => (
          <div key={t.team_id} className="space-y-1">
            <Label htmlFor={`dom-${t.team_id}`}>{t.name}: domain</Label>
            <Input
              id={`dom-${t.team_id}`}
              placeholder="kestrel.lab"
              value={domains[t.team_id] ?? ""}
              onChange={(e) => setDomains({ ...domains, [t.team_id]: e.target.value })}
            />
          </div>
        ))}
      </div>
      <div className="space-y-1">
        <p className="text-sm text-comp-text-dim">Host name for each service (empty = check it by address):</p>
        <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-6">
          {Object.keys(names).map((k) => (
            <div key={k} className="space-y-1">
              <Label htmlFor={`host-${k}`}>{k}</Label>
              <Input
                id={`host-${k}`}
                value={names[k]}
                onChange={(e) => setNames({ ...names, [k]: e.target.value })}
              />
            </div>
          ))}
        </div>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <Button size="sm" onClick={() => void save()} disabled={busy}>
        {busy ? "Saving…" : "Save names"}
      </Button>
      <p className="text-xs text-comp-text-faint">
        The checker must resolve .lab names through the range resolver (172.16.11.10). Changes reach the checker at
        the next dry run or start.
      </p>
    </div>
  );
}
