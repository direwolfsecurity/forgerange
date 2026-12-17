"use client";

// Admin > Range > Range health: one board for the whole range.
// The checker watches the grey, white and red cells every minute, and each
// team's services when the team (or a round) checks them. This page shows
// what is down first, then what went down after being up, then the rest,
// and the changes from the last 24 hours.
//
// Design rules: cyan = up, amber = partly up or "was up", red = down.
// No green (green means territory held).

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import type { LiveEntry, RangeHealth } from "@/lib/api/checker";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { ArrowLeft, RefreshCw } from "lucide-react";

const EVERY_MS = 10_000;
const CELLS: { key: "grey" | "white" | "red"; label: string }[] = [
  { key: "grey", label: "Grey cell (the range's internet)" },
  { key: "white", label: "White cell (control)" },
  { key: "red", label: "Red cell" },
];

function when(iso: string | null | undefined): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function clock(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });
}

function tone(state: string): string {
  if (state === "up") return "text-comp-telemetry";
  if (state === "degraded") return "text-comp-signal";
  if (state === "down") return "text-destructive";
  return "text-comp-text-faint";
}

// Down first, then partly up, then the rest. "Was up" sorts first inside each.
function rank(e: LiveEntry): number {
  const order: Record<string, number> = { down: 0, degraded: 1, unknown: 2, waiting: 3, up: 4 };
  return (order[e.state] ?? 5) * 2 + (e.regressed ? 0 : 1);
}

function sorted(entries: LiveEntry[]): LiveEntry[] {
  return [...entries].sort((a, b) => rank(a) - rank(b) || a.service.localeCompare(b.service));
}

function EntryTable({ entries }: { entries: LiveEntry[] }) {
  if (entries.length === 0) return <p className="text-sm text-comp-text-dim">Nothing checked yet.</p>;
  return (
    <table className="w-full text-sm">
      <thead className="text-left text-xs uppercase tracking-wide text-comp-text-dim">
        <tr>
          <th className="py-1 pr-3">Service</th>
          <th className="py-1 pr-3">Address</th>
          <th className="py-1 pr-3">State</th>
          <th className="py-1 pr-3">Since</th>
          <th className="py-1 pr-3">Checked</th>
          <th className="py-1">Why</th>
        </tr>
      </thead>
      <tbody>
        {sorted(entries).map((e) => (
          <tr key={`${e.team}\t${e.service}\t${e.address ?? ""}`} className="border-t border-comp-line">
            <td className="py-1 pr-3 font-comp-mono">{e.title || e.service}</td>
            <td className="py-1 pr-3 font-comp-mono text-comp-text-dim">{e.address ?? ""}</td>
            <td className={`py-1 pr-3 whitespace-nowrap ${tone(e.state)}`}>
              ● {e.state === "degraded" ? "partly up" : e.state}
              {e.regressed && <span className="ml-1 text-xs text-comp-signal">(was up)</span>}
            </td>
            <td className="py-1 pr-3 text-comp-text-dim whitespace-nowrap">{when(e.changed_at)}</td>
            <td className="py-1 pr-3 text-comp-text-dim whitespace-nowrap">{clock(e.checked_at)}</td>
            <td className="py-1 text-comp-text-dim">{e.state === "up" ? "" : e.problem}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Count({ entries }: { entries: LiveEntry[] }) {
  const bad = entries.filter((e) => e.state === "down" || e.state === "degraded").length;
  if (entries.length === 0) return <span className="text-comp-text-faint">no checks</span>;
  if (bad === 0) return <span className="text-comp-telemetry">all {entries.length} up</span>;
  return (
    <span className="text-comp-signal">
      {bad} of {entries.length} with a problem
    </span>
  );
}

export default function RangeHealthPage() {
  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);
  const [data, setData] = useState<RangeHealth | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadedAt, setLoadedAt] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await api.getRangeHealth(24));
      setLoadedAt(new Date().toISOString());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load range health");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!allowed) return;
    void load();
    const timer = setInterval(() => void load(), EVERY_MS);
    return () => clearInterval(timer);
  }, [allowed, load]);

  if (!allowed) {
    return <div className="p-6 text-sm text-muted-foreground">Range health is for platform admins only.</div>;
  }

  const entries = data?.live?.entries ?? [];
  const teams = Array.from(new Set(entries.filter((e) => !e.cell).map((e) => e.team))).sort();
  const changes = [...(data?.history?.changes ?? [])].reverse().slice(0, 100);

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/admin/range" className="text-xs text-comp-text-dim inline-flex items-center gap-1">
            <ArrowLeft className="w-3 h-3" /> Range inventory
          </Link>
          <h1 className="text-2xl font-semibold">Range health</h1>
          <p className="mt-1 text-sm text-muted-foreground max-w-2xl">
            The checker tries the grey, white and red cells every minute. Team services show what the team&apos;s
            last check found (their Check buttons, or a scored round). Nothing here is scored. &quot;Was up&quot;
            means it worked before and stopped.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" asChild>
            <Link href="/admin/range/checker">Service checker</Link>
          </Button>
          <Button variant="outline" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`w-4 h-4 mr-1 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {loadedAt && (
        <p className="text-xs text-comp-text-faint">
          Page updated {clock(loadedAt)}
          {data?.live?.now ? ` · checker clock ${clock(data.live.now)}` : ""} · updates every 10 seconds
        </p>
      )}
      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>
      )}
      {data && !data.configured && (
        <p className="text-sm text-comp-text-dim">
          No service checker is set up yet. See Admin &gt; Range &gt; Service checker.
        </p>
      )}
      {data?.error && <p className="text-sm text-comp-signal">Checker: {data.error}</p>}
      {data?.status && !data.status.healthy && (
        <p className="text-sm text-comp-signal">
          The checker reports a problem with itself:{" "}
          {data.status.items
            .filter((i) => i.state !== "ok")
            .map((i) => `${i.name}${i.detail ? ` (${i.detail})` : ""}`)
            .join(", ")}
        </p>
      )}

      {CELLS.map((c) => {
        const list = entries.filter((e) => e.cell === c.key);
        return (
          <section key={c.key} className="space-y-3">
            <SectionHead label={c.label} count={list.length} />
            <Panel>
              <PanelBody className="space-y-2">
                <p className="text-sm">
                  <Count entries={list} />
                </p>
                <EntryTable entries={list} />
              </PanelBody>
            </Panel>
          </section>
        );
      })}

      <section className="space-y-3">
        <SectionHead label="Teams" count={teams.length} />
        {teams.length === 0 && (
          <p className="text-sm text-comp-text-dim">No team services checked in the last 24 hours.</p>
        )}
        {teams.map((team) => {
          const list = entries.filter((e) => !e.cell && e.team === team);
          return (
            <Panel key={team}>
              <PanelBody className="space-y-2">
                <p className="text-sm">
                  <span className="font-semibold mr-2">{team}</span>
                  <Count entries={list} />
                </p>
                <EntryTable entries={list} />
              </PanelBody>
            </Panel>
          );
        })}
      </section>

      <section className="space-y-3">
        <SectionHead label="Changes, last 24 hours" count={changes.length} />
        <Panel>
          <PanelBody>
            {changes.length === 0 ? (
              <p className="text-sm text-comp-text-dim">No changes.</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {changes.map((ch, i) => (
                  <li key={`${ch.at}-${i}`} className="flex flex-wrap gap-2">
                    <span className="text-comp-text-dim whitespace-nowrap">{when(ch.at)}</span>
                    <span className="font-comp-mono">{ch.cell ? `${ch.cell}:` : `${ch.team}:`} {ch.service}</span>
                    <span className="text-comp-text-dim">{ch.from ?? "new"} →</span>
                    <span className={tone(ch.to)}>{ch.to}</span>
                    {ch.to !== "up" && ch.problem && <span className="text-comp-text-dim">({ch.problem})</span>}
                  </li>
                ))}
              </ul>
            )}
          </PanelBody>
        </Panel>
      </section>
    </div>
  );
}
