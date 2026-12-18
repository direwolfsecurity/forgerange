"use client";

// White cell: injects (business tasks). Write one, release it to every team
// (its due time starts then), and score each team's answer.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Defense, Inject, InjectAnswer } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "—";
}

function AnswerRow({ eventId, inject, answer, onDone }: {
  eventId: string; inject: Inject; answer: InjectAnswer; onDone: () => void;
}) {
  const [score, setScore] = useState(answer.score === null ? "" : String(answer.score));
  const [feedback, setFeedback] = useState(answer.feedback);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    try {
      await api.scoreAnswer(eventId, inject.id, answer.id, score.trim() === "" ? null : Number(score), feedback);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    }
  }

  return (
    <div className="rounded border border-comp-line p-3 space-y-2">
      <p className="text-sm font-semibold">
        {answer.team_name}{" "}
        <span className="font-normal text-xs text-comp-text-dim">
          {when(answer.submitted_at)}
          {answer.late && <span className="text-comp-signal"> · late</span>}
        </span>
      </p>
      <p className="text-sm whitespace-pre-wrap">{answer.answer}</p>
      <div className="grid gap-2 sm:grid-cols-[7rem_1fr_auto] items-end">
        <Input
          type="number"
          min={0}
          max={inject.points}
          placeholder={`0–${inject.points}`}
          value={score}
          onChange={(e) => setScore(e.target.value)}
          aria-label="Score"
        />
        <Input placeholder="Feedback the team sees" value={feedback} onChange={(e) => setFeedback(e.target.value)} />
        <Button size="sm" variant="outline" onClick={() => void save()}>
          {answer.score === null ? "Score" : "Change"}
        </Button>
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

export function InjectsPanel({ defense }: { defense: Defense }) {
  const eventId = defense.event_id;
  const [injects, setInjects] = useState<Inject[]>([]);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [points, setPoints] = useState("25");
  const [due, setDue] = useState("60");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setInjects(await api.listInjects(eventId));
    } catch {
      setInjects([]);
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setBusy(false);
    }
  }

  const live = defense.state === "running" || defense.state === "paused";

  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <div className="grid gap-2 sm:grid-cols-[1fr_7rem_9rem]">
          <div className="space-y-1">
            <Label htmlFor="inj-title">New inject</Label>
            <Input id="inj-title" placeholder="Write a password policy for the CEO" value={title}
                   onChange={(e) => setTitle(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="inj-points">Points</Label>
            <Input id="inj-points" type="number" min={0} max={1000} value={points} onChange={(e) => setPoints(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="inj-due">Due (minutes)</Label>
            <Input id="inj-due" type="number" min={1} value={due} onChange={(e) => setDue(e.target.value)} />
          </div>
        </div>
        <Textarea placeholder="What the team has to do, and what a good answer has in it" value={body}
                  onChange={(e) => setBody(e.target.value)} rows={4} />
        <Button
          size="sm"
          disabled={busy || !title.trim()}
          onClick={() =>
            void run(async () => {
              await api.addInject(eventId, {
                title: title.trim(), body, points: Number(points) || 0,
                due_minutes: Number(due) > 0 ? Number(due) : undefined,
              });
              setTitle("");
              setBody("");
            })
          }
        >
          Save inject (not out yet)
        </Button>
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {injects.map((inj) => (
        <div key={inj.id} className="rounded border border-comp-line-strong p-3 space-y-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <p className="font-semibold">{inj.title}</p>
              <p className="text-xs text-comp-text-dim">
                {inj.points} points ·{" "}
                {inj.released_at
                  ? `out since ${when(inj.released_at)}${inj.due_at ? `, due ${when(inj.due_at)}` : ""}`
                  : `not out yet${inj.due_minutes ? `, due ${inj.due_minutes} min after release` : ""}`}{" "}
                · {inj.answers.length} of {defense.teams.length} teams answered
              </p>
            </div>
            {!inj.released_at && (
              <div className="flex gap-2">
                <Button size="sm" disabled={busy || !live} onClick={() => void run(() => api.releaseInject(eventId, inj.id))}>
                  Release to every team
                </Button>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => void run(() => api.deleteInject(eventId, inj.id))}>
                  Delete
                </Button>
              </div>
            )}
          </div>
          {inj.body && <p className="text-sm whitespace-pre-wrap text-comp-text-dim">{inj.body}</p>}
          {inj.answers.map((a) => (
            <AnswerRow key={a.id} eventId={eventId} inject={inj} answer={a} onDone={() => void load()} />
          ))}
        </div>
      ))}
      {!live && <p className="text-xs text-comp-text-faint">Injects can be released while the event runs.</p>}
    </div>
  );
}
