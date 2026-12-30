"use client";

// White cell: which teams' flags line up. Clues only: on a team's own box
// everyone reads the same file, so two teams can honestly have the same flag.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Sharing, SharingClue } from "@/lib/api/defense";

const EVERY_MS = 30_000;

const clock = (at: string) => new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
const what = (f: { owner_name: string; box: string; question: string }) =>
  [f.owner_name, f.box, f.question].filter(Boolean).join(" · ");

function gap(clue: SharingClue): string {
  const seconds = Math.round((Date.parse(clue.later_at) - Date.parse(clue.first_at)) / 1000);
  if (seconds < 60) return `${seconds} seconds later`;
  const minutes = Math.round(seconds / 60);
  return minutes === 1 ? "1 minute later" : `${minutes} minutes later`;
}

export function SharingMap({ eventId, live }: { eventId: string; live: boolean }) {
  const [data, setData] = useState<Sharing | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api.getSharing(eventId));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the sharing clues");
    }
  }, [eventId]);

  useEffect(() => {
    void load();
    if (!live) return;
    const timer = setInterval(() => void load(), EVERY_MS);
    return () => clearInterval(timer);
  }, [load, live]);

  return (
    <div className="space-y-2">
      <h3 className="text-sm font-semibold">Who may be sharing</h3>
      <p className="text-xs text-comp-text-dim">
        Two teams submitted the same flag within {data?.close_minutes ?? 10} minutes, or one submitted an old flag the
        other had first. These are clues, not proof: both may have read it on the box themselves. No points change.
      </p>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {data && data.pairs.length === 0 && <p className="text-sm text-comp-text-dim">No clues so far.</p>}
      {data?.pairs.map((pair) => (
        <details key={pair.teams.join("|")} className="rounded border border-comp-line px-3 py-2 text-sm">
          <summary className="cursor-pointer">
            <span className="font-semibold">{pair.teams.join(" and ")}</span>
            <span className="text-comp-text-dim">
              {" "}· {pair.clues.length === 1 ? "1 flag lines up" : `${pair.clues.length} flags line up`}
            </span>
          </summary>
          <ul className="mt-2 space-y-2">
            {pair.clues.map((c) => (
              <li key={`${c.first_at}${c.later_at}${what(c)}`} className="border-t border-comp-line pt-2">
                <div>{what(c)}</div>
                <div className="text-xs text-comp-text-dim">
                  {c.first_user} ({c.first_team}) at {clock(c.first_at)}, then {c.later_user} ({c.later_team}) {gap(c)}
                </div>
                {(c.old_flag || c.same_address) && (
                  <div className="text-xs text-comp-signal">
                    {[c.old_flag && "It had already been replaced on the box", c.same_address && "Both came from the same address"]
                      .filter(Boolean).join(". ")}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </details>
      ))}
      {data && data.stale.length > 0 && (
        <details className="rounded border border-comp-line px-3 py-2 text-sm">
          <summary className="cursor-pointer">
            Expired flags no other team had submitted <span className="text-comp-text-dim">· {data.stale.length}</span>
          </summary>
          <ul className="mt-2 space-y-1 text-xs">
            {data.stale.map((s) => (
              <li key={`${s.at}${s.username}`}>
                {clock(s.at)} · {s.username} ({s.team}) · {what(s)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
