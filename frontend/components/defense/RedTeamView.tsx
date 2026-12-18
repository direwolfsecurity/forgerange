"use client";

// A red player's own view during an event: the tokens the white cell gave
// their team, the one-line dw-beacon install for a box they have taken, the
// boxes they own, and a king-of-the-hill claim they can file for sign-off.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { MyRed, TeamSide } from "@/lib/api/defense";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

function ago(iso: string): string {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 60) return `${mins} min`;
  const h = Math.floor(mins / 60);
  return `${h} h ${mins % 60} min`;
}

export function RedTeamView({ eventId, live }: {
  eventId: string; live: boolean;
}) {
  const [data, setData] = useState<MyRed | null>(null);
  const [blueTeams, setBlueTeams] = useState<TeamSide[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [agentId, setAgentId] = useState("");
  const [targetTeam, setTargetTeam] = useState("");
  const [target, setTarget] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  const load = useCallback(async () => {
    try {
      const [d, sides] = await Promise.all([
        api.getMyRed(eventId),
        api.listSides(eventId).catch(() => [] as TeamSide[]),
      ]);
      setData(d);
      setBlueTeams(sides.filter((s) => s.side === "blue"));
      if (d.agents.length > 0 && !agentId) setAgentId(d.agents[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load your red tokens");
    }
  }, [eventId, agentId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function fileClaim() {
    setBusy(true);
    setError(null);
    try {
      await api.submitRedClaim(eventId, { agent_id: agentId, blue_team_id: targetTeam, target, note });
      setSent(true);
      setTarget("");
      setNote("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not file the claim");
    } finally {
      setBusy(false);
    }
  }

  if (!data) {
    return <p className="text-sm text-comp-text-dim">{error ?? "Loading your red tokens…"}</p>;
  }

  return (
    <div className="space-y-6">
      {error && <p className="text-sm text-destructive">{error}</p>}

      <div className="space-y-3">
        <SectionHead label="Your beacon tokens" count={data.agents.length} />
        {data.agents.length === 0 ? (
          <p className="text-sm text-comp-text-dim">
            Your team is red, but the white cell has not made you a token yet. Ask your teacher.
          </p>
        ) : (
          data.agents.map((a) => (
            <Panel key={a.id}>
              <PanelBody className="space-y-2 text-sm">
                <p>
                  <span className="font-semibold">{a.handle}</span>{" "}
                  <span className="font-comp-mono text-comp-text-dim">{a.token}</span>
                </p>
                <p className="text-comp-text-dim">On a box you have taken, run:</p>
                <pre className="overflow-x-auto rounded bg-comp-panel-alt p-2 font-comp-mono text-xs">
                  sudo apt install dw-beacon{"\n"}
                  dw-beacon install {a.token}
                </pre>
                <p className="text-xs text-comp-text-dim">
                  It calls home to {data.beacon_url} every minute. Each round it is alive earns you points: more if
                  it runs as root. <span className="font-comp-mono">dw-beacon remove</span> stops it.
                </p>
              </PanelBody>
            </Panel>
          ))
        )}
      </div>

      <div className="space-y-3">
        <SectionHead label="Boxes you own" count={data.boxes.length} />
        {data.boxes.length === 0 ? (
          <p className="text-sm text-comp-text-dim">No beacons have called home yet.</p>
        ) : (
          <Panel>
            <PanelBody>
              <table className="w-full text-sm">
                <thead className="text-left text-comp-text-dim">
                  <tr>
                    <th className="py-1 pr-3">Box</th>
                    <th className="py-1 pr-3">Team</th>
                    <th className="py-1 pr-3">As</th>
                    <th className="py-1 pr-3">Owned for</th>
                    <th className="py-1">Last call</th>
                  </tr>
                </thead>
                <tbody>
                  {data.boxes.map((b) => (
                    <tr key={b.box_address} className="border-t border-comp-line">
                      <td className="py-1 pr-3 font-comp-mono">{b.box_host || b.box_address}</td>
                      <td className="py-1 pr-3">{b.blue_team_name || "—"}</td>
                      <td className="py-1 pr-3">{b.privilege}</td>
                      <td className="py-1 pr-3">{ago(b.first_seen)}</td>
                      <td className="py-1">{ago(b.last_seen)} ago</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </PanelBody>
          </Panel>
        )}
      </div>

      <div className="space-y-3">
        <SectionHead label="Claim a king-of-the-hill marker" />
        <Panel>
          <PanelBody className="space-y-3">
            <p className="text-sm text-comp-text-dim">
              Dropped your handle in a team&apos;s integrity marker? File it here. The white cell signs it off, and
              the points come to you.
            </p>
            {data.agents.length === 0 || !live ? (
              <p className="text-sm text-comp-text-dim">
                {live ? "You need a token first." : "You can file a claim while the event is running."}
              </p>
            ) : (
              <>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label>Your token</Label>
                    <select value={agentId} onChange={(e) => setAgentId(e.target.value)}
                      className="w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text">
                      {data.agents.map((a) => <option key={a.id} value={a.id}>{a.handle}</option>)}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <Label>Team you hit</Label>
                    <select value={targetTeam} onChange={(e) => setTargetTeam(e.target.value)}
                      className="w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text">
                      <option value="">Choose…</option>
                      {blueTeams.map((t) => t.team_id && (
                        <option key={t.team_id} value={t.team_id}>{t.name}</option>
                      ))}
                    </select>
                  </div>
                </div>
                <div className="space-y-1">
                  <Label>Which service / box</Label>
                  <Input value={target} onChange={(e) => setTarget(e.target.value)} placeholder="e.g. website www" />
                </div>
                <div className="space-y-1">
                  <Label>What you did (the white cell reads this)</Label>
                  <Input value={note} onChange={(e) => setNote(e.target.value)}
                    placeholder="dropped my handle in the home page" />
                </div>
                <Button size="sm" disabled={busy || !targetTeam || note.trim().length < 3}
                  onClick={() => void fileClaim()}>
                  File the claim
                </Button>
                {sent && <p className="text-sm text-comp-text-dim">Filed. It is waiting for the white cell.</p>}
              </>
            )}
          </PanelBody>
        </Panel>
      </div>
    </div>
  );
}
