"use client";

// White cell: everything anyone typed, right or wrong, newest first. An old
// flag, or the same flag from two teams minutes apart, is a clue to sharing,
// never proof.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Submission, SubmitOutcome } from "@/lib/api/defense";

const EVERY_MS = 15_000;

const WORD: Record<SubmitOutcome, string> = {
  captured: "captured",
  logged: "right, no points left",
  again: "still has access",
  expired: "expired flag",
  own: "own box",
  wrong: "wrong",
};

export function SubmissionLog({ eventId, live }: { eventId: string; live: boolean }) {
  const [rows, setRows] = useState<Submission[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hideWrong, setHideWrong] = useState(false);

  const load = useCallback(async () => {
    try {
      setRows(await api.listSubmissions(eventId));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the log");
    }
  }, [eventId]);

  useEffect(() => {
    void load();
    if (!live) return;
    const timer = setInterval(() => void load(), EVERY_MS);
    return () => clearInterval(timer);
  }, [load, live]);

  const seen = (rows ?? []).filter((r) => !hideWrong || r.outcome !== "wrong");

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Everything submitted</h3>
        <label className="flex items-center gap-2 text-xs text-comp-text-dim">
          <input type="checkbox" checked={hideWrong} onChange={(e) => setHideWrong(e.target.checked)} />
          Hide wrong answers
        </label>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      {rows && seen.length === 0 && <p className="text-sm text-comp-text-dim">Nothing yet.</p>}
      {seen.length > 0 && (
        <div className="max-h-96 overflow-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-comp-text-dim">
              <tr>
                <th className="py-1 pr-4">When</th>
                <th className="py-1 pr-4">Who</th>
                <th className="py-1 pr-4">Typed</th>
                <th className="py-1 pr-4">Result</th>
                <th className="py-1 pr-4">For</th>
                <th className="py-1">From</th>
              </tr>
            </thead>
            <tbody>
              {seen.map((r) => (
                <tr key={r.id} className="border-t border-comp-line align-top">
                  <td className="py-1 pr-4 whitespace-nowrap text-comp-text-dim">{new Date(r.at).toLocaleTimeString()}</td>
                  <td className="py-1 pr-4">{r.username} <span className="text-comp-text-dim">({r.team_name})</span></td>
                  <td className="py-1 pr-4 font-comp-mono text-xs break-all">{r.typed}</td>
                  <td className="py-1 pr-4">
                    {WORD[r.outcome]}
                    {r.points > 0 && <span className="font-comp-mono"> +{r.points}</span>}
                    {r.place !== null && <span className="text-comp-text-dim"> · place {r.place}</span>}
                    {r.old_flag && r.outcome !== "expired" && <span className="text-comp-signal"> · old flag</span>}
                  </td>
                  <td className="py-1 pr-4">{[r.owner_name, r.box, r.question].filter(Boolean).join(" · ") || "—"}</td>
                  <td className="py-1 font-comp-mono text-xs">{r.address}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
