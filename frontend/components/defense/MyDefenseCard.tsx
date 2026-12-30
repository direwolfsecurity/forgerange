"use client";

// My team: the team's score in each defense event it is in (one in set-up only when
// a blue team has questions to answer).
// Opens the team's own detail: every service, what failed last, and the
// white cell's score changes with their reasons. Scores are evidence, not grades.

import { useEffect, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import type { MyDefense, TeamScore } from "@/lib/api/defense";
import { Panel, PanelBody } from "@/components/competition/Panel";

const STATE_TONE = {
  up: "bg-comp-telemetry/15 text-comp-telemetry",
  partly: "bg-comp-signal/15 text-comp-signal",
  down: "bg-destructive/15 text-destructive",
} as const;

function Detail({ eventId, teamId }: { eventId: string; teamId: string }) {
  const [detail, setDetail] = useState<TeamScore | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getTeamScore(eventId, teamId)
      .then(setDetail)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load the details"));
  }, [eventId, teamId]);

  if (error) return <p className="text-sm text-destructive">{error}</p>;
  if (!detail) return <p className="text-sm text-comp-text-dim">Loading…</p>;

  return (
    <div className="space-y-3">
      <ul className="grid gap-2 sm:grid-cols-2">
        {detail.team.services.map((s) => (
          <li key={s.service} className="rounded border border-comp-line px-3 py-2 text-sm">
            <div className="flex items-center justify-between gap-2">
              <span className="font-comp-mono">{s.service}</span>
              <span className={`rounded px-2 py-0.5 font-comp-mono text-xs ${STATE_TONE[s.state]}`}>
                level {s.level}/{s.max_level}
              </span>
            </div>
            <p className="mt-1 text-xs text-comp-text-dim">
              {s.points} points · up {Math.round(s.uptime)}% of rounds
            </p>
            {s.problem && <p className="mt-1 text-xs text-comp-text">Last problem: {s.problem}</p>}
          </li>
        ))}
      </ul>
      {detail.adjustments.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs uppercase tracking-wide text-comp-text-dim">White cell score changes</p>
          <ul className="text-sm space-y-1">
            {detail.adjustments.map((a) => (
              <li key={a.id}>
                <span className="font-comp-mono">{a.points > 0 ? `+${a.points}` : a.points}</span> {a.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export function MyDefenseCard() {
  const [events, setEvents] = useState<MyDefense[]>([]);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    api
      .getMyDefense()
      .then((e) => setEvents(e ?? []))
      .catch(() => setEvents([]));
  }, []);

  if (events.length === 0) return null;

  return (
    <div className="space-y-3">
      {events.map((e) => {
        const key = `${e.event_id}:${e.team_id}`;
        return (
          <Panel key={key}>
            <PanelBody className="space-y-3">
              <div className="flex flex-wrap items-baseline justify-between gap-3">
                <div>
                  <p className="text-xs uppercase tracking-wide text-comp-text-dim">
                    Defense event · {e.state === "ended" ? "final" : e.state === "setup" ? "not started yet" : e.state}
                  </p>
                  <h3 className="text-lg font-semibold">{e.event_name}</h3>
                  <p className="text-sm text-comp-text-dim">{e.team_name}</p>
                </div>
                {e.state !== "setup" && <div className="text-right">
                  <p className="font-comp-mono text-3xl text-comp-text">{e.score}</p>
                  <p className="text-xs text-comp-text-dim">
                    {Math.round(e.percent)}% of service points
                    {e.rank ? ` · place ${e.rank} of ${e.teams_in_event}` : ""}
                  </p>
                </div>}
              </div>
              <div className="flex gap-3 text-sm">
                {e.state !== "setup" && <button
                  type="button"
                  className="underline text-comp-text-dim hover:text-comp-text"
                  onClick={() => setOpen(open === key ? null : key)}
                >
                  {open === key ? "Hide details" : "Show details"}
                </button>}
                <Link className="underline text-comp-text-dim hover:text-comp-text" href={`/events/${e.event_id}/team`}>
                  {e.state === "setup" ? "Questions about your network" : "Questions, injects and incident reports"}
                </Link>
                <Link className="underline text-comp-text-dim hover:text-comp-text" href={`/events/${e.event_id}/board`}>
                  Scoreboard
                </Link>
              </div>
              {open === key && <Detail eventId={e.event_id} teamId={e.team_id} />}
            </PanelBody>
          </Panel>
        );
      })}
    </div>
  );
}
