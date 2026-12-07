"use client";

// Practice labs going now and in the last 12 hours, with the real reason a lab
// failed. Students only see "The lab could not start."; the teacher sees why
// here (app/routes/practice_servers.py recent_labs).

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { PracticeLabRow } from "@/lib/api/practiceServers";

function when(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function PracticeLabsPanel() {
  const [rows, setRows] = useState<PracticeLabRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await api.listRecentPracticeLabs());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the labs");
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 15000);
    return () => window.clearInterval(timer);
  }, [load]);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          Labs going now and in the last 12 hours. Students only see &ldquo;The lab could not start&rdquo;; the reason is here.
        </p>
        <Button variant="outline" size="sm" onClick={() => void load()}>
          Refresh
        </Button>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="overflow-x-auto rounded-md border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 text-left">
            <tr>
              <th className="px-3 py-2">Started</th>
              <th className="px-3 py-2">Handle</th>
              <th className="px-3 py-2">Lab</th>
              <th className="px-3 py-2">Server</th>
              <th className="px-3 py-2">State</th>
              <th className="px-3 py-2">Why</th>
            </tr>
          </thead>
          <tbody>
            {(rows ?? []).map((row) => (
              <tr key={row.id} className="border-t align-top">
                <td className="px-3 py-2 whitespace-nowrap">{when(row.created_at)}</td>
                <td className="px-3 py-2">{row.handle}</td>
                <td className="px-3 py-2">
                  {row.lab} <span className="text-muted-foreground">· level {row.level}</span>
                </td>
                <td className="px-3 py-2 whitespace-nowrap">
                  {row.server ?? "—"}
                  {row.bridge && <span className="text-muted-foreground"> · {row.bridge}</span>}
                </td>
                <td className="px-3 py-2 whitespace-nowrap">
                  {row.failed ? <span className="text-destructive">failed</span> : row.state}
                  {!row.failed && row.state === "starting" && row.progress && (
                    <span className="text-muted-foreground"> · {row.progress}</span>
                  )}
                </td>
                <td className="px-3 py-2 font-mono text-xs break-all">{row.error ?? ""}</td>
              </tr>
            ))}
            {rows !== null && rows.length === 0 && (
              <tr>
                <td colSpan={6} className="px-3 py-4 text-center text-muted-foreground">
                  No labs in the last 12 hours.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
