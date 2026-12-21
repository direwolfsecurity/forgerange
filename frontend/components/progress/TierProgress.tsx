"use client";

// Tier progress: every team's way along a path, for the teacher.
// The timeline puts a dot on the day each tier was signed off, so pace and
// stalls show at a glance. The table under it has the same facts with dates,
// the ticks on the step a team is working on, and what the service checker
// last found. It is evidence for grading, never a grade: nothing here turns
// into a mark by itself.
//
// Design rules: no green (green means territory held). Dots are cyan
// (information), "was up" services are amber (attention), down is red.

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Download, RefreshCw } from "lucide-react";

import { api } from "@/lib/api";
import type { PathDetail, PathProgress, ProgressTeam } from "@/lib/api/paths";
import { saveTextFile } from "@/lib/api/teamEquipment";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canReadTeams } from "@/lib/capabilities/teams";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";

const DAY_MS = 24 * 60 * 60 * 1000;

// Timeline geometry (SVG units; the drawing scales to the panel's width).
const LABEL_W = 150;
const PLOT_W = 820;
const RIGHT_PAD = 20;
const ROW_H = 30;
const AXIS_H = 28;
const DOT_R = 9;

function shortDate(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString([], { month: "short", day: "numeric" });
}

function longDate(iso: string | null | undefined): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function startOfDay(ms: number): number {
  const d = new Date(ms);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
}

interface Dot {
  team: string;
  tier: number;
  title: string;
  ready: boolean;
  at: number;
}

// Tick marks on the time axis: every day for a short span, else every week.
function axisTicks(start: number, end: number): number[] {
  const days = (end - start) / DAY_MS;
  const step = days <= 14 ? 1 : days <= 70 ? 7 : 28;
  const ticks: number[] = [];
  for (let t = startOfDay(start); t <= end; t += step * DAY_MS) {
    if (t >= start) ticks.push(t);
  }
  return ticks;
}

function Timeline({ data, now }: { data: PathProgress; now: number }) {
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const tierOf = useMemo(() => {
    const map: Record<string, { n: number; title: string }> = {};
    data.steps.forEach((s, n) => {
      map[s.id] = { n, title: s.title };
    });
    return map;
  }, [data.steps]);

  const dots: Dot[] = [];
  for (const team of data.teams) {
    for (const cell of team.cells) {
      const tier = tierOf[cell.step_id];
      if (!tier) continue;
      if (cell.signed_at) {
        dots.push({ team: team.name, tier: tier.n, title: tier.title, at: new Date(cell.signed_at).getTime(), ready: false });
      } else if (cell.ticks_total > 0 && cell.ticks_done >= cell.ticks_total && cell.last_tick_at) {
        // Every task ticked, not signed off yet: waiting for the teacher.
        dots.push({ team: team.name, tier: tier.n, title: tier.title, at: new Date(cell.last_tick_at).getTime(), ready: true });
      }
    }
  }
  if (dots.length === 0) {
    return <p className="text-sm text-comp-text-dim">No tier is signed off or waiting for you yet. Dots appear here as teams finish tiers.</p>;
  }

  const first = Math.min(...dots.map((d) => d.at));
  const start = startOfDay(first) - DAY_MS / 2;
  const end = Math.max(now, first + DAY_MS);
  const x = (t: number) => LABEL_W + ((t - start) / (end - start)) * PLOT_W;
  const rows = data.teams;
  const height = AXIS_H + rows.length * ROW_H + 8;
  const width = LABEL_W + PLOT_W + RIGHT_PAD;

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto"
        role="img"
        aria-label="When each team passed each tier"
        onMouseLeave={() => setHover(null)}
      >
        {axisTicks(start, end).map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={AXIS_H - 6} y2={height - 4} className="stroke-comp-line" strokeWidth={1} />
            <text x={x(t)} y={AXIS_H - 12} textAnchor="middle" className="fill-comp-text-faint" fontSize={11}>
              {shortDate(new Date(t).toISOString())}
            </text>
          </g>
        ))}
        <line x1={x(now)} x2={x(now)} y1={AXIS_H - 6} y2={height - 4} className="stroke-comp-text-dim" strokeDasharray="3 3" />
        {rows.map((team, i) => {
          const cy = AXIS_H + i * ROW_H + ROW_H / 2;
          const mine = dots.filter((d) => d.team === team.name).sort((a, b) => a.at - b.at || a.tier - b.tier);
          // Dots on the same day would sit on top of each other: push each
          // one right until it clears the one before.
          const xs: number[] = [];
          for (const d of mine) {
            const want = x(d.at);
            const prev = xs.length ? xs[xs.length - 1] : -Infinity;
            xs.push(Math.max(want, prev + DOT_R * 2 + 3));
          }
          return (
            <g key={team.team_id}>
              <text x={LABEL_W - 10} y={cy + 4} textAnchor="end" className="fill-comp-text" fontSize={13}>
                {team.name}
              </text>
              <line x1={LABEL_W} x2={LABEL_W + PLOT_W} y1={cy} y2={cy} className="stroke-comp-line" strokeWidth={1} />
              {mine.map((d, j) => (
                <g
                  key={`${d.tier}`}
                  onMouseEnter={() =>
                    setHover({
                      x: xs[j] / width,
                      y: cy / height,
                      text: d.ready
                        ? `${team.name}: ${d.title}, every task ticked ${longDate(new Date(d.at).toISOString())}; waiting for your sign-off`
                        : `${team.name}: ${d.title}, signed off ${longDate(new Date(d.at).toISOString())}`,
                    })
                  }
                >
                  {/* A bigger invisible circle makes the dot easy to hover. */}
                  <circle cx={xs[j]} cy={cy} r={DOT_R + 5} fill="transparent" />
                  {d.ready ? (
                    <circle cx={xs[j]} cy={cy} r={DOT_R - 1} className="fill-comp-panel stroke-comp-telemetry" strokeWidth={2} strokeDasharray="3 2" />
                  ) : (
                    <circle cx={xs[j]} cy={cy} r={DOT_R} className="fill-comp-telemetry stroke-comp-panel" strokeWidth={2} />
                  )}
                  <text
                    x={xs[j]}
                    y={cy + 4}
                    textAnchor="middle"
                    className={d.ready ? "fill-comp-telemetry" : "fill-comp-base"}
                    fontSize={11}
                    fontWeight={600}
                  >
                    {d.tier}
                  </text>
                </g>
              ))}
            </g>
          );
        })}
      </svg>
      {hover && (
        <div
          className="pointer-events-none absolute z-10 -translate-x-1/2 -translate-y-full rounded border border-comp-line-strong bg-comp-panel-alt px-2 py-1 text-xs text-comp-text whitespace-nowrap"
          style={{ left: `${hover.x * 100}%`, top: `calc(${hover.y * 100}% - 12px)` }}
        >
          {hover.text}
        </div>
      )}
      <p className="mt-1 text-xs text-comp-text-faint">
        A filled dot is a tier you signed off. A hollow dot is a tier with every task ticked, waiting for your sign-off. The number is the tier; the dashed line is now. Hover a dot for the date.
      </p>
    </div>
  );
}

function ServicesCell({ team, checker }: { team: ProgressTeam; checker: PathProgress["checker"] }) {
  if (checker === "off") return <span className="text-comp-text-faint">no checker</span>;
  const s = team.services;
  if (!s) return <span className="text-comp-text-faint">not checked</span>;
  const tone = s.up === s.total ? "text-comp-telemetry" : s.up === 0 ? "text-destructive" : "text-comp-signal";
  return (
    <span title={s.checked_at ? `checked ${longDate(s.checked_at)}` : undefined}>
      <span className={tone}>
        {s.up} of {s.total} up
      </span>
      {s.regressed > 0 && <span className="ml-1 text-xs text-comp-signal">({s.regressed} was up)</span>}
    </span>
  );
}

function ProgressTable({ data }: { data: PathProgress }) {
  const titleOf = Object.fromEntries(data.steps.map((s) => [s.id, s.title]));
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-xs uppercase tracking-wide text-comp-text-dim">
          <tr>
            <th className="py-1 pr-3">Team</th>
            <th className="py-1 pr-3">Passed</th>
            <th className="py-1 pr-3">Working on</th>
            <th className="py-1 pr-3">Last activity</th>
            <th className="py-1 pr-3">Services now</th>
            {data.steps.map((s, n) => (
              <th key={s.id} className="py-1 pr-2 text-center" title={s.title}>
                {n}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.teams.map((team) => {
            const current = team.cells.find((c) => c.step_id === team.current_step);
            return (
              <tr key={team.team_id} className="border-t border-comp-line align-top">
                <td className="py-1 pr-3 font-semibold whitespace-nowrap">{team.name}</td>
                <td className="py-1 pr-3 whitespace-nowrap">
                  {team.passed} of {data.steps.length}
                </td>
                <td className="py-1 pr-3">
                  {team.current_step ? (
                    <>
                      {titleOf[team.current_step] ?? team.current_step}
                      {current && current.ticks_total > 0 && (
                        <span className="ml-1 text-xs text-comp-text-dim">
                          ({current.ticks_done} of {current.ticks_total} tasks)
                        </span>
                      )}
                    </>
                  ) : (
                    <span className="text-comp-text-faint">not set</span>
                  )}
                </td>
                <td className="py-1 pr-3 text-comp-text-dim whitespace-nowrap">{longDate(team.last_activity_at)}</td>
                <td className="py-1 pr-3 whitespace-nowrap">
                  <ServicesCell team={team} checker={data.checker} />
                </td>
                {team.cells.map((c) => (
                  <td
                    key={c.step_id}
                    className="py-1 pr-2 text-center text-xs whitespace-nowrap"
                    title={
                      c.signed_at
                        ? `${titleOf[c.step_id]}: signed off ${longDate(c.signed_at)}`
                        : c.ticks_done
                          ? `${titleOf[c.step_id]}: ${c.ticks_done} of ${c.ticks_total} tasks, last ${longDate(c.last_tick_at)}`
                          : titleOf[c.step_id]
                    }
                  >
                    {c.signed_at ? (
                      <span className="text-comp-telemetry">{shortDate(c.signed_at)}</span>
                    ) : c.ticks_done ? (
                      <span className="text-comp-text-dim">
                        {c.ticks_done}/{c.ticks_total}
                      </span>
                    ) : (
                      <span className="text-comp-text-faint">·</span>
                    )}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-comp-text-faint">
        Tier columns: the date it was signed off, or tasks ticked so far (2/5), or a dot if not started. Hover a column
        number for the tier&apos;s name.
      </p>
    </div>
  );
}

// embedded: shown as the Tiers tab of Class > Progress, without the back
// link and page title.
export function TierProgress({ pathId, embedded = false }: { pathId: string; embedded?: boolean }) {
  const { capabilities } = useAppShell();
  const allowed = canReadTeams(capabilities);
  const [path, setPath] = useState<PathDetail | null>(null);
  const [data, setData] = useState<PathProgress | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadedAt, setLoadedAt] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [detail, progress] = await Promise.all([api.getPath(pathId), api.getPathProgress(pathId)]);
      setPath(detail);
      setLoadedAt(Date.now());
      setData({ ...progress, teams: [...progress.teams].sort((a, b) => b.passed - a.passed || a.name.localeCompare(b.name)) });
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load progress");
    } finally {
      setLoading(false);
    }
  }, [pathId]);

  useEffect(() => {
    if (allowed) void load();
  }, [allowed, load]);

  async function downloadCsv() {
    try {
      const text = await api.getPathProgressCsv(pathId);
      saveTextFile(text ?? "", `${path?.title ?? "path"} progress.csv`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download");
    }
  }

  if (!allowed) {
    return <div className={embedded ? "text-sm text-muted-foreground" : "p-6 text-sm text-muted-foreground"}>Tier progress is for teachers.</div>;
  }

  return (
    <div className={embedded ? "space-y-6" : "p-6 space-y-6"}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          {!embedded && (
            <>
              <Link href={`/paths/${pathId}`} className="text-xs text-comp-text-dim inline-flex items-center gap-1">
                <ArrowLeft className="w-3 h-3" /> {path?.title ?? "Path"}
              </Link>
              <h1 className="text-2xl font-semibold">Tier progress</h1>
            </>
          )}
          <p className="mt-1 text-sm text-muted-foreground max-w-2xl">
            When each team passed each tier, what it is working on now, and whether its services answer. Use it as
            evidence when you grade; nothing here is a grade by itself.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => void downloadCsv()} disabled={!data}>
            <Download className="w-4 h-4 mr-1" /> Download CSV
          </Button>
          <Button variant="outline" onClick={() => void load()} disabled={loading}>
            <RefreshCw className={`w-4 h-4 mr-1 ${loading ? "animate-spin" : ""}`} /> Refresh
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>
      )}
      {data?.checker === "error" && (
        <p className="text-sm text-comp-signal">Service checker: {data.checker_error}</p>
      )}

      {data && (
        <>
          <section className="space-y-3">
            <SectionHead label="Timeline" count={data.teams.length} />
            <Panel>
              <PanelBody>
                <Timeline data={data} now={loadedAt} />
              </PanelBody>
            </Panel>
          </section>
          <section className="space-y-3">
            <SectionHead label="Every team" count={data.teams.length} />
            <Panel>
              <PanelBody>
                {data.teams.length === 0 ? (
                  <p className="text-sm text-comp-text-dim">No teams yet.</p>
                ) : (
                  <ProgressTable data={data} />
                )}
              </PanelBody>
            </Panel>
          </section>
        </>
      )}
    </div>
  );
}
