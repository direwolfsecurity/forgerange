"use client";

// The defense event scoreboard: one row per team, best first.
// Sized to fill the screen it's on, so a 75-inch touch board or a projector
// shows every team without scrolling. Text scales with the screen width.
//
// Design rules: cyan = up, amber = partly up, red = down. Never green
// (green means territory held). Team identity is the name, not a colour.

import type { Board, BoardService } from "@/lib/api/defense";

function tone(state: BoardService["state"]): string {
  if (state === "up") return "border-comp-telemetry text-comp-telemetry";
  if (state === "partly") return "border-comp-signal text-comp-signal";
  return "border-destructive text-destructive";
}

const STATE_WORD: Record<BoardService["state"], string> = { up: "up", partly: "partly up", down: "down" };

function stateLine(board: Board): string {
  if (board.state === "running") return `Round ${board.rounds} · every ${board.round_minutes} min`;
  if (board.state === "paused") return `Paused after round ${board.rounds}`;
  if (board.state === "ended") return `Final · ${board.rounds} rounds`;
  return "Not started";
}

export function Scoreboard({ board, fill = false }: { board: Board; fill?: boolean }) {
  if (!board.visible) {
    return (
      <div className={`flex items-center justify-center ${fill ? "h-full" : "py-16"}`}>
        <p className="text-[clamp(1.5rem,3vw,4rem)] text-comp-text-dim">The scoreboard is hidden for now.</p>
      </div>
    );
  }
  return (
    <div className={`flex flex-col gap-[1vh] ${fill ? "h-full" : ""}`}>
      <div className="flex items-baseline justify-between gap-4">
        <h1 className="text-[clamp(1.5rem,3vw,4rem)] font-semibold">{board.event_name}</h1>
        <span className="text-[clamp(1rem,1.6vw,2.2rem)] text-comp-text-dim">{stateLine(board)}</span>
      </div>
      {board.teams.length === 0 && <p className="text-comp-text-dim">No teams yet.</p>}
      <ol className={`flex flex-col gap-[1vh] ${fill ? "flex-1 min-h-0" : ""}`}>
        {board.teams.map((team) => (
          <li
            key={team.name}
            className="flex flex-1 min-h-0 items-center gap-[2vw] rounded-md border border-comp-line bg-comp-panel px-[1.5vw] py-[0.8vh]"
          >
            <span className="w-[3ch] text-[clamp(1.5rem,3.2vw,4.5rem)] font-semibold text-comp-text-dim tabular-nums">
              {team.rank}
            </span>
            <div className="flex min-w-0 flex-1 flex-col gap-[0.6vh]">
              <span className="truncate text-[clamp(1.2rem,2.4vw,3.4rem)] font-semibold">{team.name}</span>
              <div className="flex flex-wrap gap-[0.5vw]">
                {team.services.map((s) => (
                  <span
                    key={s.service}
                    className={`rounded border px-[0.6vw] py-[0.2vh] text-[clamp(0.75rem,1.1vw,1.6rem)] ${tone(s.state)}`}
                    title={`${s.service}: ${STATE_WORD[s.state]} · ${Math.round(s.uptime)}% of points so far`}
                  >
                    {s.check_name || s.service} {STATE_WORD[s.state]}
                  </span>
                ))}
              </div>
            </div>
            <div className="flex flex-col items-end">
              <span className="text-[clamp(1.5rem,3.4vw,5rem)] font-semibold tabular-nums">
                {Math.round(team.score)}
              </span>
              <span className="text-[clamp(0.75rem,1.1vw,1.6rem)] text-comp-text-dim tabular-nums">
                {team.side === "red" ? "red team" : `${Math.round(team.percent)}% of service points`}
                {team.injects > 0 && ` · +${Math.round(team.injects)} injects`}
                {team.incidents > 0 && ` · +${Math.round(team.incidents)} incident reports`}
                {team.questions > 0 && ` · +${Math.round(team.questions)} questions`}
                {team.side === "blue" && team.red_earned > 0 && ` · +${Math.round(team.red_earned)} captures`}
                {team.red > 0 && ` · −${Math.round(team.red)} red`}
                {team.adjustments !== 0 && ` · ${team.adjustments > 0 ? "+" : ""}${Math.round(team.adjustments)} white cell`}
              </span>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
