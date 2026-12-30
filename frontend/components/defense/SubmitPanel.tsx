"use client";

// A player submits a flag or answers a question for their team. Shows nothing
// when this team can't submit in this event (blue teams, by default).

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { MyObjectives, SubmitResult } from "@/lib/api/defense";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

function inWords(r: SubmitResult): string {
  return r.outcome === "captured" ? `${r.message} +${r.points} points (place ${r.place}).` : r.message;
}

export function AnswerForm({ label, placeholder, button, running, onSend, words = inWords }: {
  label: string; placeholder: string; button: string; running: boolean;
  onSend: (text: string) => Promise<SubmitResult>;
  words?: (r: SubmitResult) => string;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ good: boolean; text: string } | null>(null);

  async function send() {
    setBusy(true);
    setResult(null);
    try {
      const r = await onSend(text);
      setResult({ good: r.outcome === "captured", text: words(r) });
      if (r.outcome !== "wrong") setText("");
    } catch (err) {
      setResult({ good: false, text: err instanceof Error ? err.message : "Could not send it" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="space-y-2"
      onSubmit={(e) => {
        e.preventDefault();
        void send();
      }}
    >
      <div className="flex gap-2">
        <Input aria-label={label} value={text} maxLength={200} placeholder={placeholder} autoComplete="off"
               disabled={!running} onChange={(e) => setText(e.target.value)} />
        <Button type="submit" size="sm" disabled={busy || !running || !text.trim()}>{button}</Button>
      </div>
      {result && (
        <p role="status" className={result.good ? "text-sm text-comp-telemetry" : "text-sm text-comp-signal"}>
          {result.text}
        </p>
      )}
    </form>
  );
}

function rule(mine: MyObjectives): string {
  const tiers = mine.tier_percents.map((p) => `${p}%`).join(", then ");
  const after = mine.tier_after_percent > 0 ? `${mine.tier_after_percent}%` : "no points";
  return `Teams that get there first earn more: ${tiers}. After that, ${after}.`;
}

export function SubmitPanel({ eventId, teamId, running, onScored }: {
  eventId: string; teamId: string; running: boolean; onScored: () => void;
}) {
  const [mine, setMine] = useState<MyObjectives | null>(null);
  // An answered question leaves the open list along with its form, so its result shows by the captures.
  const [answered, setAnswered] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMine(await api.getMyObjectives(eventId, teamId));
    } catch {
      setMine(null);
    }
  }, [eventId, teamId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function send(answer: string, objectiveId?: string): Promise<SubmitResult> {
    const result = await api.submitObjective(eventId, { team_id: teamId, answer, objective_id: objectiveId });
    if (result.points > 0) onScored();
    setAnswered(objectiveId && result.outcome === "captured" ? inWords(result) : null);
    if (result.outcome === "captured" || result.outcome === "logged") await load();
    return result;
  }

  if (!mine?.can_submit) return null;
  const open = mine.objectives.filter((o) => !o.captured);
  const done = mine.objectives.filter((o) => o.captured);

  return (
    <div className="space-y-3">
      <SectionHead label="Submit a flag" />
      <Panel>
        <PanelBody className="space-y-4">
          <AnswerForm label="Flag" placeholder="DW{…}" button="Submit" running={running} onSend={(t) => send(t)} />
          <p className="text-xs text-comp-text-dim">
            {running ? rule(mine) : "You can submit while the event is running."} To prove you still hold a box, use
            dw-beacon, not the flag.
          </p>
          {open.map((o) => (
            <div key={o.id} className="space-y-2 border-t border-comp-line pt-3">
              <p className="text-sm">
                {o.question}{" "}
                <span className="text-comp-text-dim">
                  {[o.team_name, o.box].filter(Boolean).join(" · ")} · up to {o.points} points
                </span>
              </p>
              {o.kind === "fixed" && (
                <AnswerForm label={o.question} placeholder="Your answer" button="Answer" running={running}
                            onSend={(t) => send(t, o.id)} />
              )}
            </div>
          ))}
          {answered && <p role="status" className="text-sm text-comp-telemetry">{answered}</p>}
          {done.length > 0 && (
            <ul className="space-y-1 border-t border-comp-line pt-3 text-sm">
              {done.map((o) => (
                <li key={o.id} className="flex justify-between gap-4">
                  <span>{[o.team_name, o.box, o.question].filter(Boolean).join(" · ")}</span>
                  <span className="font-comp-mono">+{o.earned}</span>
                </li>
              ))}
            </ul>
          )}
        </PanelBody>
      </Panel>
    </div>
  );
}
