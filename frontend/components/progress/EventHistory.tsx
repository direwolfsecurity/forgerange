"use client";

// Event history (menu plan, Tim 2026-12-18): every ended defense event,
// with each team's (or each player's) final place, score and side, as
// frozen at End. Filter by class and by the dates events ended. The CSV is
// one line per player per event, for a gradebook. Nothing here is a grade
// by itself.

import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import type { SchoolClass } from "@/lib/api/classes";
import type { EventHistory as History, HistoryCell, HistoryFilter, HistoryRow } from "@/lib/api/defense";
import { saveTextFile } from "@/lib/api/teamEquipment";
import { Button } from "@/components/ui/button";

type View = "teams" | "players";

function shortDate(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "";
}

function Cell({ cell, view }: { cell: HistoryCell | undefined; view: View }) {
  if (!cell) return <span className="text-muted-foreground">—</span>;
  const tip =
    `${cell.team_name} · ${cell.side} · place ${cell.rank} of ${cell.teams_in_event}` +
    (cell.side === "red" ? ` · red earned ${cell.red_earned}` : ` · services ${cell.percent}%`);
  return (
    <span title={tip} className="whitespace-nowrap">
      <span className="font-medium tabular-nums">{cell.total}</span>
      <span className="text-xs text-muted-foreground">
        {" "}
        {cell.rank}/{cell.teams_in_event}
      </span>
      {cell.side === "red" && (
        <span className="ml-1 rounded border border-border px-1 text-[10px] uppercase tracking-wide">red</span>
      )}
      {view === "players" && <span className="block text-xs text-muted-foreground">{cell.team_name}</span>}
    </span>
  );
}

export function EventHistory() {
  const [classes, setClasses] = useState<SchoolClass[]>([]);
  const [filter, setFilter] = useState<HistoryFilter>({});
  const [view, setView] = useState<View>("teams");
  const [data, setData] = useState<History | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api
      .listClasses()
      .then((c) => setClasses(c ?? []))
      .catch(() => setClasses([]));
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await api.getEventHistory(filter));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load event history");
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    void load();
  }, [load]);

  async function downloadCsv() {
    try {
      const text = await api.getEventHistoryCsv(filter);
      saveTextFile(text ?? "", "event history.csv");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download");
    }
  }

  const rows: HistoryRow[] = data ? (view === "teams" ? data.teams : data.players) : [];

  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground max-w-2xl">
        Every defense event that has ended: final score, place and side, as they stood at End. Later team or roster
        changes do not change these. Use it as evidence when you grade; nothing here is a grade by itself.
      </p>

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs text-muted-foreground space-y-1">
          <span className="block">Class</span>
          <select
            className="h-9 rounded-md border bg-background px-2 text-sm text-foreground"
            value={filter.classId ?? ""}
            onChange={(e) => setFilter({ ...filter, classId: e.target.value || undefined })}
          >
            <option value="">All players in the school</option>
            {classes.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-muted-foreground space-y-1">
          <span className="block">Ended from</span>
          <input
            type="date"
            className="h-9 rounded-md border bg-background px-2 text-sm text-foreground"
            value={filter.since ?? ""}
            onChange={(e) => setFilter({ ...filter, since: e.target.value || undefined })}
          />
        </label>
        <label className="text-xs text-muted-foreground space-y-1">
          <span className="block">to</span>
          <input
            type="date"
            className="h-9 rounded-md border bg-background px-2 text-sm text-foreground"
            value={filter.until ?? ""}
            onChange={(e) => setFilter({ ...filter, until: e.target.value || undefined })}
          />
        </label>
        <div className="flex rounded-md border overflow-hidden text-sm">
          {(["teams", "players"] as View[]).map((v) => (
            <button
              key={v}
              onClick={() => setView(v)}
              className={"px-3 h-9 " + (view === v ? "bg-accent text-accent-foreground font-medium" : "text-muted-foreground")}
            >
              {v === "teams" ? "Teams" : "Players"}
            </button>
          ))}
        </div>
        <div className="ml-auto flex gap-2">
          <Button variant="outline" onClick={() => void downloadCsv()} disabled={!data || data.events.length === 0}>
            <Download className="w-4 h-4 mr-1" /> Download CSV
          </Button>
          <Button variant="outline" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`w-4 h-4 mr-1 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>}
      {!data && !error && <p className="text-sm text-muted-foreground">Loading…</p>}
      {data && data.events.length === 0 && (
        <p className="text-sm text-muted-foreground">
          No ended events{filter.classId || filter.since || filter.until ? " for this filter" : " yet"}. An event shows
          up here once the white cell presses End.
        </p>
      )}

      {data && data.events.length > 0 && (
        <div className="rounded-md border overflow-x-auto">
          <table className="text-sm">
            <thead className="bg-muted/40 text-left">
              <tr>
                <th className="px-3 py-2 sticky left-0 bg-muted/40">{view === "teams" ? "Team" : "Player"}</th>
                <th className="px-3 py-2">Events</th>
                {data.events.map((e) => (
                  <th key={e.event_id} className="px-3 py-2 whitespace-nowrap">
                    {e.name}
                    <span className="block text-xs font-normal text-muted-foreground">
                      {shortDate(e.ended_at)} · {e.teams_in_event} teams
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t">
                  <td className="px-3 py-2 sticky left-0 bg-background whitespace-nowrap font-medium">{r.name}</td>
                  <td className="px-3 py-2 text-muted-foreground tabular-nums">{Object.keys(r.cells).length}</td>
                  {data.events.map((e) => (
                    <td key={e.event_id} className="px-3 py-2 align-top">
                      <Cell cell={r.cells[e.event_id]} view={view} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && data.events.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Each cell: final score, then place out of the teams in that event. Red marks a team that played red.
        </p>
      )}
    </div>
  );
}
