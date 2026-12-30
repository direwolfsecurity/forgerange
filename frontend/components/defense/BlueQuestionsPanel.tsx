"use client";

// White cell: questions every blue team answers about its own network. Some
// come from the inventory with each team's right answers filled in.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Defense, Objective, SuggestedQuestion, TeamSide } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const SELECT = "w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text";
const REFRESH_MS = 20_000;
const POINTS = 5;

type Draft = { id: string | null; question: string; points: string; perTeam: boolean; all: string; teams: Record<string, string> };

const EMPTY: Draft = { id: null, question: "", points: "", perTeam: false, all: "", teams: {} };

const lines = (text: string) => text.split("\n").map((a) => a.trim()).filter(Boolean);
const joined = (answers: Record<string, string[]>) =>
  Object.fromEntries(Object.entries(answers).map(([team, list]) => [team, list.join("\n")]));

function said(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong";
}

export function BlueQuestionsPanel({ defense }: { defense: Defense }) {
  const eventId = defense.event_id;
  const [items, setItems] = useState<Objective[] | null>(null);
  const [blue, setBlue] = useState<TeamSide[]>([]);
  const [suggested, setSuggested] = useState<SuggestedQuestion[]>([]);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [list, sides, known] = await Promise.all([
        api.listObjectives(eventId),
        api.listSides(eventId),
        api.listSuggestedQuestions(eventId),
      ]);
      setItems(list.filter((o) => o.kind === "blue"));
      setBlue(sides.filter((s) => s.side === "blue"));
      setSuggested(known);
    } catch (err) {
      setError(said(err));
    }
  }, [eventId]);

  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), REFRESH_MS);
    return () => clearInterval(timer);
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

  async function save() {
    const teamAnswers = draft.perTeam
      ? Object.fromEntries(blue.map((t) => [t.team_id, lines(draft.teams[t.team_id] ?? "")]))
      : {};
    const body = {
      question: draft.question.trim(),
      points: draft.points.trim() === "" ? POINTS : Number(draft.points),
      answers: draft.perTeam ? [] : lines(draft.all),
      team_answers: teamAnswers,
    };
    await run(async () => {
      if (draft.id) await api.updateObjective(eventId, draft.id, body);
      else await api.addObjective(eventId, { ...body, kind: "blue", team_id: null, box: "", shown: true });
      setDraft(EMPTY);
    });
  }

  function edit(o: Objective) {
    const perTeam = Object.keys(o.team_answers).length > 0;
    const shared = o.answers.join("\n");
    setDraft({
      id: o.id, question: o.question, points: String(o.points), perTeam, all: shared,
      // A team without its own answer uses the shared one: keep that when it is saved again.
      teams: { ...Object.fromEntries(blue.map((t) => [t.team_id, shared])), ...joined(o.team_answers) },
    });
  }

  const ended = defense.state === "ended";
  const unused = suggested.filter((s) => !items?.some((o) => o.question === s.question));
  const answered = draft.perTeam ? blue.some((t) => lines(draft.teams[t.team_id] ?? "").length > 0) : lines(draft.all).length > 0;
  const missing = draft.perTeam ? blue.filter((t) => lines(draft.teams[t.team_id] ?? "").length === 0) : [];
  const name = (id: string) => defense.teams.find((t) => t.team_id === id)?.name ?? "A team no longer here";

  return (
    <div className="space-y-4">
      <p className="text-sm text-comp-text-dim">
        Questions blue teams answer about their own network and its documentation. They can start now, before the event
        does. Every team earns the full points and has three tries at each question. A wrong answer costs no points.
      </p>

      {!ended && (
        <form className="space-y-3" onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}>
          {!draft.id && unused.length > 0 && (
            <div className="space-y-1">
              <Label htmlFor="bq-start">Start from</Label>
              <select id="bq-start" className={SELECT} value={unused.some((s) => s.question === draft.question) ? draft.question : ""}
                      onChange={(e) => {
                        const pick = unused.find((s) => s.question === e.target.value);
                        setDraft(pick ? { ...EMPTY, question: pick.question, perTeam: true, teams: joined(pick.team_answers) } : EMPTY);
                      }}>
                <option value="">My own question</option>
                {unused.map((s) => (
                  <option key={s.question} value={s.question}>{s.question}</option>
                ))}
              </select>
              <p className="text-xs text-comp-text-dim">
                These come from the range inventory, with the answers filled in. Check them before you add one.
              </p>
            </div>
          )}
          <div className="grid gap-3 sm:grid-cols-[1fr_8rem]">
            <div className="space-y-1">
              <Label htmlFor="bq-question">{draft.id ? "Change the question" : "Question"}</Label>
              <Input id="bq-question" value={draft.question} maxLength={300}
                     placeholder="Who does the runbook say to call first?"
                     onChange={(e) => setDraft({ ...draft, question: e.target.value })} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="bq-points">Points</Label>
              <Input id="bq-points" type="number" min={0} max={1000} value={draft.points} placeholder={String(POINTS)}
                     onChange={(e) => setDraft({ ...draft, points: e.target.value })} />
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={draft.perTeam}
                   onChange={(e) => setDraft({ ...draft, perTeam: e.target.checked })} />
            Each team has its own right answer
          </label>
          {draft.perTeam ? (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {blue.map((t) => (
                <div key={t.team_id} className="space-y-1">
                  <Label htmlFor={`bq-${t.team_id}`}>{t.name}</Label>
                  <Textarea id={`bq-${t.team_id}`} rows={2} value={draft.teams[t.team_id] ?? ""}
                            onChange={(e) => setDraft({ ...draft, teams: { ...draft.teams, [t.team_id]: e.target.value } })} />
                </div>
              ))}
              {blue.length === 0 && <p className="text-sm text-comp-text-dim">Put a team on the blue side first.</p>}
            </div>
          ) : (
            <div className="space-y-1">
              <Label htmlFor="bq-all">Right answer</Label>
              <Textarea id="bq-all" rows={2} value={draft.all}
                        onChange={(e) => setDraft({ ...draft, all: e.target.value })} />
            </div>
          )}
          <p className="text-xs text-comp-text-dim">
            One per line if there is more than one way to write it. Capitals and extra spaces don&apos;t matter.
            {answered && missing.length > 0 && ` Without an answer, ${missing.map((t) => t.name).join(", ")} won't see the question.`}
            {draft.id && " Changing an answer gives every team its three tries back."}
          </p>
          <div className="flex gap-2">
            <Button type="submit" size="sm" disabled={busy || draft.question.trim().length < 3 || !answered}>
              {draft.id ? "Save" : "Add"}
            </Button>
            {draft.id && <Button type="button" size="sm" variant="ghost" onClick={() => setDraft(EMPTY)}>Cancel</Button>}
          </div>
        </form>
      )}
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

      {items && items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-comp-text-dim">
              <tr>
                <th className="py-1 pr-4">Question</th>
                <th className="py-1 pr-4">Points</th>
                <th className="py-1 pr-4">Right answer</th>
                <th className="py-1 pr-4">Answered by</th>
                <th className="py-1" />
              </tr>
            </thead>
            <tbody>
              {items.map((o) => (
                <tr key={o.id} className="border-t border-comp-line align-top">
                  <td className="py-2 pr-4">{o.question}</td>
                  <td className="py-2 pr-4 font-comp-mono">{o.points}</td>
                  <td className="py-2 pr-4 text-xs">
                    {o.answers.length > 0 && <div className="font-comp-mono">{o.answers.join(" / ")}</div>}
                    {Object.entries(o.team_answers).map(([team, list]) => (
                      <div key={team}>
                        <span className="text-comp-text-dim">{name(team)}:</span>{" "}
                        <span className="font-comp-mono">{list.join(" / ")}</span>
                      </div>
                    ))}
                    {o.unanswerable.length > 0 && (
                      <div className="text-comp-signal">No answer for {o.unanswerable.join(", ")}, so they don&apos;t see it</div>
                    )}
                  </td>
                  <td className="py-2 pr-4">
                    {o.captured_by.length > 0 ? o.captured_by.join(", ") : <span className="text-comp-text-faint">no one yet</span>}
                    {o.out_of_tries.length > 0 && (
                      <div className="text-xs text-comp-text-dim">Out of tries: {o.out_of_tries.join(", ")}</div>
                    )}
                  </td>
                  <td className="py-1 text-right">
                    {!ended && (
                      <>
                        <Button size="sm" variant="ghost" disabled={busy} onClick={() => edit(o)}>Edit</Button>
                        <Button size="sm" variant="ghost" disabled={busy}
                                onClick={() => void run(() => api.updateObjective(eventId, o.id, { shown: !o.shown }))}>
                          {o.shown ? "Hide" : "Show to blue"}
                        </Button>
                        <Button size="sm" variant="ghost" disabled={busy}
                                onClick={() => void run(async () => {
                                  await api.deleteObjective(eventId, o.id);
                                  if (draft.id === o.id) setDraft(EMPTY);
                                })}>
                          Remove
                        </Button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items && items.length === 0 && <p className="text-sm text-comp-text-dim">No questions for blue yet.</p>}
    </div>
  );
}
