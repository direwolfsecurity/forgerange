"use client";

// A blue team's questions about its own network and documentation. Open from
// set-up. Shows nothing when there are none.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { MyObjectives, SubmitResult } from "@/lib/api/defense";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { AnswerForm } from "@/components/defense/SubmitPanel";

const EVERY_MS = 20_000;

function inWords(r: SubmitResult): string {
  return r.outcome === "captured" ? `${r.message} +${r.points} points.` : r.message;
}

export function BlueQuestions({ eventId, teamId, onScored }: {
  eventId: string; teamId: string; onScored: () => void;
}) {
  const [mine, setMine] = useState<MyObjectives | null>(null);

  // An answered question leaves the open list along with its form, so its result shows by the answered ones.
  const [answered, setAnswered] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMine(await api.getMyObjectives(eventId, teamId));
    } catch {
      // Keep what is on the page; the next try may work.
    }
  }, [eventId, teamId]);

  // Teammates answer too.
  useEffect(() => {
    void load();
    const timer = setInterval(() => void load(), EVERY_MS);
    return () => clearInterval(timer);
  }, [load]);

  if (!mine || mine.questions.length === 0) return null;
  const open = mine.questions.filter((q) => q.earned === null);
  const done = mine.questions.filter((q) => q.earned !== null);

  async function send(id: string, answer: string): Promise<SubmitResult> {
    try {
      const result = await api.submitObjective(eventId, { team_id: teamId, answer, objective_id: id });
      if (result.points > 0) onScored();
      setAnswered(result.outcome === "captured" ? inWords(result) : null);
      return result;
    } finally {
      await load();
    }
  }

  return (
    <div className="space-y-3">
      <SectionHead label="Know your network" count={open.length} />
      <Panel>
        <PanelBody className="space-y-4">
          <p className="text-sm text-comp-text-dim">
            Look in your own systems and documents. The first right answer from anyone on your team counts, and your team
            has three tries at each question.
          </p>
          {open.map((q) => (
            <div key={q.id} className="space-y-2 border-t border-comp-line pt-3">
              <p className="text-sm">
                {q.question}{" "}
                <span className="text-comp-text-dim">
                  {q.points} points · {q.tries_left === 0 ? "no tries left"
                    : `${q.tries_left} ${q.tries_left === 1 ? "try" : "tries"} left`}
                </span>
              </p>
              <AnswerForm label={q.question} placeholder="Your answer" button="Answer" words={inWords}
                          running={mine.questions_open && q.tries_left > 0} onSend={(t) => send(q.id, t)} />
            </div>
          ))}
          {answered && <p role="status" className="text-sm text-comp-telemetry">{answered}</p>}
          {done.length > 0 && (
            <ul className="space-y-1 border-t border-comp-line pt-3 text-sm">
              {done.map((q) => (
                <li key={q.id} className="flex justify-between gap-4">
                  <span>
                    {q.question} <span className="text-comp-text-dim">answered by {q.answered_by}</span>
                  </span>
                  <span className="font-comp-mono">+{q.earned}</span>
                </li>
              ))}
            </ul>
          )}
        </PanelBody>
      </Panel>
    </div>
  );
}
