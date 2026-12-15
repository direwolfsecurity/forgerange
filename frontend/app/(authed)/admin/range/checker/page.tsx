"use client";

// Admin > Range > Service checker: the four-level checks (ping, handshake,
// health, integrity) that score every team's services in rounds. The
// checker is its own server (range repo, assets/white/checker); ForgeRange
// sends it a path's services and each team's marker, starts and pauses its
// rounds, and shows the latest round here.
//
// Design rules: no green for "up" (green means territory held). A level
// reached is a filled bar in the text colour; a service below its best
// gets the amber signal edge.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";

import { api } from "@/lib/api";
import type { CheckerOverview, CheckerResult } from "@/lib/api/checker";
import type { PathSummary } from "@/lib/api/paths";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canManageInfrastructure } from "@/lib/capabilities/infrastructure";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ArrowLeft, Pause, Play, RefreshCw, Send, StepForward } from "lucide-react";

const SELECT_CLASS = "h-9 rounded-md border border-input bg-background px-2 text-sm";
const LEVEL_NAMES = ["ping", "handshake", "health", "integrity"];

function when(iso: string | null | undefined): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function Bars({ level, max }: { level: number; max: number }) {
  return (
    <span className="inline-flex gap-0.5" aria-hidden="true">
      {[1, 2, 3, 4].map((n) => (
        <span
          key={n}
          className={
            n <= level
              ? "h-3 w-2 bg-comp-text"
              : n <= max
                ? "h-3 w-2 border border-comp-line-strong"
                : "h-3 w-2 border border-dashed border-comp-line"
          }
        />
      ))}
    </span>
  );
}

export default function CheckerPage() {
  const { capabilities } = useAppShell();
  const allowed = canManageInfrastructure(capabilities);

  const [data, setData] = useState<CheckerOverview | null>(null);
  const [paths, setPaths] = useState<PathSummary[]>([]);
  const [pathId, setPathId] = useState("");
  const [minutes, setMinutes] = useState("15");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [picked, setPicked] = useState<CheckerResult | null>(null);

  const load = useCallback(async () => {
    try {
      const [overview, list] = await Promise.all([api.getChecker(), api.listPaths()]);
      setData(overview);
      const teamPaths = list.filter((p) => p.unit === "team");
      setPaths(teamPaths);
      setPathId((current) => current || teamPaths[0]?.id || "");
      if (overview.info) setMinutes((m) => (m === "15" ? String(overview.info?.clock.round_minutes ?? 15) : m));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the checker");
    }
  }, []);

  useEffect(() => {
    if (!allowed) return;
    void load();
    const t = setInterval(() => void load(), 30000);
    return () => clearInterval(t);
  }, [allowed, load]);

  async function act(what: () => Promise<string>) {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      setNote(await what());
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "The checker did not take it");
    } finally {
      setBusy(false);
    }
  }

  async function openCell(team: string, service: string) {
    try {
      const round = await api.getCheckerRound();
      setPicked(round.results.find((r) => r.team === team && r.service === service) ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the round");
    }
  }

  if (!allowed) {
    return <div className="p-6 text-sm text-muted-foreground">The service checker is for platform admins only.</div>;
  }

  const clock = data?.info?.clock;
  const board = data?.board;
  const minutesNumber = Number(minutes);

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/admin/range" className="text-xs text-comp-text-dim inline-flex items-center gap-1">
            <ArrowLeft className="w-3 h-3" /> Range inventory
          </Link>
          <h1 className="text-2xl font-semibold">Service checker</h1>
          <p className="mt-1 text-sm text-muted-foreground max-w-2xl">
            Every round, the checker tries each team&apos;s services at four levels: ping, handshake, health and
            integrity. A service joins when its team passes the step that adds it. Integrity looks for the
            team&apos;s marker. Check files and plugins live on the checker (range repo, assets/white/checker).
          </p>
        </div>
        <Button variant="outline" onClick={() => void load()}>
          <RefreshCw className="w-4 h-4 mr-1" /> Check again
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm whitespace-pre-wrap">
          {error}
        </div>
      )}
      {note && <p className="text-sm text-comp-text-dim">{note}</p>}

      {data && !data.configured && (
        <Panel>
          <PanelBody className="text-sm text-comp-text-dim">
            No service checker is set up. Install it from the range repo (<code>assets/white/checker</code>), make a
            token there with <code>sudo checker token add forgerange control</code>, and put
            FORGERANGE_CHECKER_URL and FORGERANGE_CHECKER_TOKEN in ForgeRange&apos;s .env.
          </PanelBody>
        </Panel>
      )}
      {data?.error && <p className="text-sm text-comp-signal">{data.error}</p>}

      {data?.configured && (
        <section className="space-y-3">
          <SectionHead label="Control" />
          <Panel>
            <PanelBody className="space-y-4 text-sm">
              <div className="flex flex-wrap items-center gap-3">
                <select
                  aria-label="Path"
                  className={SELECT_CLASS}
                  value={pathId}
                  onChange={(e) => setPathId(e.target.value)}
                >
                  {paths.length === 0 && <option value="">No team path loaded</option>}
                  {paths.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title} {p.version}
                    </option>
                  ))}
                </select>
                <Button
                  disabled={busy || !pathId}
                  onClick={() =>
                    void act(async () => {
                      const r = await api.sendCheckerServices(pathId);
                      let text = `Sent ${r.services} services for ${r.teams} teams (${r.markers} with a marker).`;
                      if (r.left_out.length) text += ` Left out (name the checker can't take): ${r.left_out.join(", ")}.`;
                      return text;
                    })
                  }
                >
                  <Send className="w-4 h-4 mr-1" /> Send services
                </Button>
                <span className="text-xs text-comp-text-dim">
                  Last sent {when(data.info?.services_loaded_at)}: {data.info?.services ?? 0} services,{" "}
                  {data.info?.teams ?? 0} teams.
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <span className="font-comp-mono">
                  {clock?.running ? "Running" : "Paused"}, round {clock?.round ?? 0}
                </span>
                <span className="text-comp-text-dim">every</span>
                <Input
                  aria-label="Minutes between rounds"
                  className="w-20 font-comp-mono"
                  inputMode="numeric"
                  value={minutes}
                  onChange={(e) => setMinutes(e.target.value.replace(/[^0-9]/g, ""))}
                />
                <span className="text-comp-text-dim">minutes</span>
                {clock?.running ? (
                  <Button
                    variant="outline"
                    disabled={busy}
                    onClick={() => void act(async () => (await api.setCheckerClock(false), "Rounds paused."))}
                  >
                    <Pause className="w-4 h-4 mr-1" /> Pause
                  </Button>
                ) : (
                  <Button
                    disabled={busy || !(minutesNumber >= 1 && minutesNumber <= 1440)}
                    onClick={() =>
                      void act(async () => {
                        const c = await api.setCheckerClock(true, minutesNumber);
                        return `Rounds every ${c.round_minutes} minutes, starting now.`;
                      })
                    }
                  >
                    <Play className="w-4 h-4 mr-1" /> Start rounds
                  </Button>
                )}
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() =>
                    void act(async () => {
                      const r = await api.runCheckerRound();
                      return `Round ${r.round}: ${r.results} checks.`;
                    })
                  }
                >
                  <StepForward className="w-4 h-4 mr-1" /> Run a round now
                </Button>
              </div>
              {data.info && (data.info.missing_plugins.length > 0 || data.info.services_without_check_file.length > 0) && (
                <p className="text-xs text-comp-signal">
                  {data.info.missing_plugins.length > 0 && <>Missing plugins: {data.info.missing_plugins.join(", ")}. </>}
                  {data.info.services_without_check_file.length > 0 && (
                    <>No check file (ping and handshake only): {data.info.services_without_check_file.join(", ")}.</>
                  )}
                </p>
              )}
            </PanelBody>
          </Panel>
        </section>
      )}

      {board && (
        <section className="space-y-3">
          <SectionHead label={`Round ${board.round} · ${when(board.started)}`} count={board.teams.length} />
          <Panel>
            <PanelBody className="overflow-x-auto">
              <table className="text-sm">
                <thead>
                  <tr className="text-left text-xs text-comp-text-dim">
                    <th className="pr-6 py-1 font-normal">Team</th>
                    {board.services.map((s) => (
                      <th key={s} className="pr-6 py-1 font-normal font-comp-mono">
                        {s}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {board.teams.map((team) => (
                    <tr key={team} className="border-t border-comp-line">
                      <td className="pr-6 py-2">{team}</td>
                      {board.services.map((s) => {
                        const cell = board.cells[team]?.[s];
                        if (!cell) return <td key={s} className="pr-6 py-2 text-comp-text-faint">·</td>;
                        const short = cell.level < cell.max_level;
                        return (
                          <td key={s} className="pr-6 py-2">
                            <button
                              type="button"
                              onClick={() => void openCell(team, s)}
                              className={`inline-flex items-center gap-2 rounded px-1.5 py-1 font-comp-mono text-xs border ${
                                short ? "border-comp-signal" : "border-transparent"
                              }`}
                              title={`${team} ${s}: level ${cell.level} of ${cell.max_level}`}
                            >
                              <Bars level={cell.level} max={cell.max_level} />
                              {cell.level}/{cell.max_level}
                            </button>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-xs text-comp-text-dim">
                Bars: {LEVEL_NAMES.join(", ")}. A dashed bar has no check written yet. Click a service to see
                what each check said.
              </p>
            </PanelBody>
          </Panel>
        </section>
      )}

      {picked && (
        <section className="space-y-3">
          <SectionHead label={`${picked.team} · ${picked.service} · ${picked.address ?? ""}`} />
          <Panel>
            <PanelBody className="space-y-2 text-sm">
              {picked.waiting && <p className="text-comp-text-dim">{picked.waiting}</p>}
              {picked.levels.map((l) => (
                <div key={l.level}>
                  <div className="font-comp-mono">
                    {l.level} {l.name}: <span className={l.state === "fail" || l.state === "missing" ? "text-comp-signal" : ""}>{l.state}</span>
                  </div>
                  {l.steps.length > 0 ? (
                    l.steps.map((s, i) => (
                      <div key={i} className="pl-4 font-comp-mono text-xs text-comp-text-dim">
                        {s.plugin}: {s.output}
                      </div>
                    ))
                  ) : (
                    l.detail && <div className="pl-4 text-xs text-comp-text-dim">{l.detail}</div>
                  )}
                </div>
              ))}
            </PanelBody>
          </Panel>
        </section>
      )}
    </div>
  );
}
