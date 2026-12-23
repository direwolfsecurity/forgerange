"use client";

// White cell: the event's flags and questions. ForgeRange makes each flag; for
// now someone puts it on the box by hand. "New flag" replaces it, and the old
// one stays good for one more round.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Defense, Objective, ObjectiveBody } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const SELECT = "w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text";
const NOBODY = "none";

type What = "pair" | "root" | "user" | "fixed";
const POINTS = { root: 50, user: 25, fixed: 5 };

function said(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong";
}

export function ObjectivesPanel({ defense }: { defense: Defense }) {
  const eventId = defense.event_id;
  const [items, setItems] = useState<Objective[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [what, setWhat] = useState<What>("pair");
  const [team, setTeam] = useState("");
  const [box, setBox] = useState("");
  const [question, setQuestion] = useState("");
  const [answers, setAnswers] = useState("");
  const [points, setPoints] = useState("");

  const load = useCallback(async () => {
    try {
      setItems(await api.listObjectives(eventId));
    } catch (err) {
      setError(said(err));
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function run(work: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(said(err));
    } finally {
      await load();
      setBusy(false);
    }
  }

  function bodies(): ObjectiveBody[] {
    const common = { team_id: team === NOBODY ? null : team, box: box.trim() };
    if (what === "fixed") {
      return [{
        ...common, kind: "fixed", question: question.trim(), shown: true,
        points: points.trim() === "" ? POINTS.fixed : Number(points),
        answers: answers.split("\n").map((a) => a.trim()).filter(Boolean),
      }];
    }
    const levels = what === "pair" ? (["user", "root"] as const) : [what];
    return levels.map((level) => ({
      ...common, kind: "flag", question: level === "root" ? "Root flag" : "User flag", shown: false, answers: [],
      points: what === "pair" || points.trim() === "" ? POINTS[level] : Number(points),
    }));
  }

  async function add() {
    await run(async () => {
      for (const body of bodies()) await api.addObjective(eventId, body);
      setBox("");
      setQuestion("");
      setAnswers("");
      setPoints("");
    });
  }

  const ready = team !== "" && (what === "fixed" ? question.trim().length >= 3 && answers.trim() !== "" : box.trim() !== "");
  const ended = defense.state === "ended";

  return (
    <div className="space-y-4">
      <p className="text-sm text-comp-text-dim">
        ForgeRange makes each flag. For now you put it on the box yourself: only root should be able to read a root flag.
        Players can submit any flag they find; questions appear in their list.
      </p>

      {!ended && (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void add();
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="space-y-1">
              <Label htmlFor="ob-what">Add</Label>
              <select id="ob-what" className={SELECT} value={what} onChange={(e) => setWhat(e.target.value as What)}>
                <option value="pair">A user flag and a root flag</option>
                <option value="user">A user flag</option>
                <option value="root">A root flag</option>
                <option value="fixed">A question</option>
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="ob-team">Whose box</Label>
              <select id="ob-team" className={SELECT} value={team} onChange={(e) => setTeam(e.target.value)}>
                <option value="">Choose…</option>
                {defense.teams.map((t) => (
                  <option key={t.team_id} value={t.team_id}>{t.name}</option>
                ))}
                <option value={NOBODY}>Nobody&apos;s (no blue team loses)</option>
              </select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="ob-box">Box</Label>
              <Input id="ob-box" value={box} maxLength={120} placeholder="www" onChange={(e) => setBox(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ob-points">Points</Label>
              <Input id="ob-points" type="number" min={0} max={1000} disabled={what === "pair"}
                     value={what === "pair" ? "" : points}
                     placeholder={what === "pair" ? `${POINTS.user} and ${POINTS.root}` : String(POINTS[what])}
                     onChange={(e) => setPoints(e.target.value)} />
            </div>
          </div>
          {what === "fixed" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="ob-question">Question</Label>
                <Input id="ob-question" value={question} maxLength={300} placeholder="What version is the web server?"
                       onChange={(e) => setQuestion(e.target.value)} />
                <p className="text-xs text-comp-text-faint">
                  The answer can be passed around, so keep the points low.
                </p>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ob-answers">Right answers, one per line</Label>
                <textarea id="ob-answers" rows={2} value={answers} onChange={(e) => setAnswers(e.target.value)}
                          className={SELECT} />
              </div>
            </div>
          )}
          <Button type="submit" size="sm" disabled={busy || !ready}>Add</Button>
        </form>
      )}

      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

      {items && items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-comp-text-dim">
              <tr>
                <th className="py-1 pr-4">Team and box</th>
                <th className="py-1 pr-4">What</th>
                <th className="py-1 pr-4">Points</th>
                <th className="py-1 pr-4">Flag or answer now</th>
                <th className="py-1 pr-4">Captured by</th>
                <th className="py-1" />
              </tr>
            </thead>
            <tbody>
              {items.map((o) => (
                <tr key={o.id} className="border-t border-comp-line align-top">
                  <td className="py-2 pr-4">{o.team_name || "Nobody"}{o.box && ` · ${o.box}`}</td>
                  <td className="py-2 pr-4">{o.question}</td>
                  <td className="py-2 pr-4 font-comp-mono">{o.points}</td>
                  <td className="py-2 pr-4 font-comp-mono text-xs break-all">{o.flag ?? o.answers.join(" / ")}</td>
                  <td className="py-2 pr-4">
                    {o.captured_by.length > 0 ? o.captured_by.join(", ") : <span className="text-comp-text-faint">no one yet</span>}
                  </td>
                  <td className="py-1 text-right whitespace-nowrap">
                    {o.kind === "flag" && !ended && (
                      <Button size="sm" variant="ghost" disabled={busy}
                              title="Replace it. The old one stays good for one more round."
                              onClick={() => void run(() => api.newObjectiveFlag(eventId, o.id))}>
                        New flag
                      </Button>
                    )}
                    {!ended && (
                      <Button size="sm" variant="ghost" disabled={busy}
                              title={o.shown ? "Players see this in their list" : "Players don't see this in their list"}
                              onClick={() => void run(() => api.updateObjective(eventId, o.id, { shown: !o.shown }))}>
                        {o.shown ? "Hide" : "Show to players"}
                      </Button>
                    )}
                    {o.captured_by.length === 0 && !ended && (
                      <Button size="sm" variant="ghost" disabled={busy}
                              onClick={() => void run(() => api.deleteObjective(eventId, o.id))}>
                        Remove
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items && items.length === 0 && <p className="text-sm text-comp-text-dim">No flags or questions yet.</p>}
    </div>
  );
}
