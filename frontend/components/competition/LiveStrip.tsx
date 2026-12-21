// frontend/components/competition/LiveStrip.tsx
//
// The amber live-event strip (menu plan, Tim 2026-12-18). Amber is the signal
// colour: "something is live right now". One line per live event, so a player
// in two events gets both (that is the picker). Never green.

"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import type { LiveEvent } from "@/lib/api/defense";
import { cn } from "@/lib/utils";

type Props = {
  events: LiveEvent[];
  // "player": links to the team's event page. "white": links to Defense scoring.
  role: "player" | "white";
};

function timeLeft(nextAt: string | null, now: number): string | null {
  if (!nextAt) return null;
  const ms = new Date(nextAt).getTime() - now;
  if (Number.isNaN(ms)) return null;
  if (ms <= 0) return "next round any moment";
  const total = Math.ceil(ms / 1000);
  const m = Math.floor(total / 60);
  const s = String(total % 60).padStart(2, "0");
  return `next round in ${m}:${s}`;
}

export function LiveStrip({ events, role }: Props) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (events.length === 0) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [events.length]);

  if (events.length === 0) return null;

  return (
    <div className="border-b border-comp-signal/40 bg-comp-signal/10" role="status" aria-live="polite">
      {events.slice(0, 3).map((ev) => {
        const paused = ev.state === "paused";
        const left = paused ? null : timeLeft(ev.next_round_at, now);
        return (
          <div
            key={`${ev.event_id}-${ev.team_id ?? "white"}`}
            className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-1.5 text-sm"
          >
            <span
              className={cn(
                "rounded px-1.5 py-0.5 font-mono text-[11px] font-semibold uppercase tracking-wider",
                paused ? "border border-comp-signal text-comp-signal" : "bg-comp-signal text-black",
              )}
            >
              {paused ? "Paused" : "Live"}
            </span>
            <span className="font-medium">{ev.event_name}</span>
            <span className="text-muted-foreground">
              {ev.round === 0 ? "no rounds scored yet" : `round ${ev.round}`}
              {left ? ` · ${left}` : ""}
              {paused ? " · the clock is stopped" : ""}
            </span>
            {role === "player" && ev.team_name && (
              <span className="text-muted-foreground">
                {ev.team_name}
                {ev.side ? ` · ${ev.side} team` : ""}
              </span>
            )}
            <span className="ml-auto flex gap-3">
              {role === "player" ? (
                <>
                  <Link className="underline-offset-2 hover:underline" href={`/events/${ev.event_id}/team`}>Event</Link>
                  <Link className="underline-offset-2 hover:underline" href={`/events/${ev.event_id}/board`}>Scoreboard</Link>
                </>
              ) : (
                <>
                  <Link className="underline-offset-2 hover:underline" href={`/events/${ev.event_id}/defense`}>Defense scoring</Link>
                  <Link className="underline-offset-2 hover:underline" href={`/events/${ev.event_id}/board`}>Scoreboard</Link>
                </>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}
