"use client";

// Defense scoring for one event: the white cell's control page.
// Set up (path, round length, weights), dry run, start / pause / resume / end,
// show or hide the scoreboard, make a public link, and add score changes.
// The backend decides who may use it; this page only shows what it says.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { api } from "@/lib/api";
import type { Board, Defense, DefenseAdjustment, DryRun } from "@/lib/api/defense";
import type { PathSummary } from "@/lib/api/paths";
import { Panel, PanelBody, SectionHead } from "@/components/competition";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Scoreboard } from "@/components/defense/Scoreboard";
import { NamesSettings } from "@/components/defense/NamesSettings";
import { CaptureRules } from "@/components/defense/CaptureRules";
import { BlueQuestionsPanel } from "@/components/defense/BlueQuestionsPanel";
import { ObjectivesPanel } from "@/components/defense/ObjectivesPanel";
import { SharingMap } from "@/components/defense/SharingMap";
import { SubmissionLog } from "@/components/defense/SubmissionLog";
import { RedPanel } from "@/components/defense/RedPanel";
import { SidesPanel } from "@/components/defense/SidesPanel";
import { InjectsPanel } from "@/components/defense/InjectsPanel";
import { IncidentsPanel } from "@/components/defense/IncidentsPanel";
import { TimelinePanel } from "@/components/defense/TimelinePanel";

const EVERY_MS = 15_000;

const STATE_WORDS: Record<Defense["state"], string> = {
  setup: "Setting up",
  running: "Running",
  paused: "Paused",
  ended: "Ended",
};

function message(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong";
}

export default function DefenseControlPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const [defense, setDefense] = useState<Defense | null>(null);
  const [board, setBoard] = useState<Board | null>(null);
  const [paths, setPaths] = useState<PathSummary[]>([]);
  const [adjustments, setAdjustments] = useState<DefenseAdjustment[]>([]);
  const [dryRun, setDryRun] = useState<DryRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  // Setup form
  const [pathId, setPathId] = useState("");
  const [minutes, setMinutes] = useState("15");
  const [weights, setWeights] = useState<Record<string, string>>({});

  // Start options
  const [greySnap, setGreySnap] = useState(true);
  const [teamSnaps, setTeamSnaps] = useState(true);

  // Adjustment form
  const [adjTeam, setAdjTeam] = useState("");
  const [adjPoints, setAdjPoints] = useState("");
  const [adjReason, setAdjReason] = useState("");

  const fillForm = useCallback((d: Defense) => {
    setPathId(d.path_id ?? "");
    setMinutes(String(d.round_minutes));
    const w: Record<string, string> = {};
    for (const [k, v] of Object.entries(d.weights)) w[k] = String(v);
    setWeights(w);
  }, []);

  const loadBoard = useCallback(async () => {
    try {
      setBoard(await api.getBoard(eventId));
    } catch {
      setBoard(null);
    }
  }, [eventId]);

  const loadAll = useCallback(async () => {
    try {
      const d = await api.getDefense(eventId);
      setDefense(d);
      fillForm(d);
      setError(null);
      if (d.can_manage) {
        const [p, a] = await Promise.all([api.listPaths(), api.listAdjustments(eventId).catch(() => [])]);
        setPaths(p.filter((x) => x.unit === "team"));
        setAdjustments(a);
      }
      await loadBoard();
    } catch (err) {
      setError(message(err));
    }
  }, [eventId, fillForm, loadBoard]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const timer = setInterval(() => void loadBoard(), EVERY_MS);
    return () => clearInterval(timer);
  }, [loadBoard]);

  // The event page links to a section (#setup, #run, #flags), which exists only once this has loaded.
  const loaded = defense !== null;
  useEffect(() => {
    if (loaded && window.location.hash) {
      document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
    }
  }, [loaded]);

  async function act(name: string, run: () => Promise<Defense | void>) {
    setBusy(name);
    setError(null);
    try {
      const d = await run();
      if (d) {
        setDefense(d);
        fillForm(d);
      }
      await loadBoard();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(null);
    }
  }

  async function saveSetup() {
    const w: Record<string, number> = {};
    for (const [k, v] of Object.entries(weights)) {
      const n = Number(v);
      if (v.trim() !== "" && Number.isFinite(n)) w[k] = n;
    }
    await act("save", () =>
      api.setDefense(eventId, {
        path_id: pathId || undefined,
        round_minutes: Number(minutes) || 15,
        weights: w,
      }),
    );
  }

  async function runDryRun() {
    setBusy("dry");
    setError(null);
    try {
      setDryRun(await api.dryRun(eventId));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(null);
    }
  }

  async function addAdjustment() {
    setBusy("adj");
    setError(null);
    try {
      await api.addAdjustment(eventId, {
        team_id: adjTeam,
        points: Number(adjPoints),
        reason: adjReason.trim(),
      });
      setAdjPoints("");
      setAdjReason("");
      setAdjustments(await api.listAdjustments(eventId));
      await loadBoard();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(null);
    }
  }

  async function removeAdjustment(id: string) {
    setBusy("adj");
    try {
      await api.deleteAdjustment(eventId, id);
      setAdjustments(await api.listAdjustments(eventId));
      await loadBoard();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(null);
    }
  }

  if (!defense) {
    return (
      <div className="p-6 font-comp-body text-sm text-comp-text-dim">
        {error ?? "Loading…"}
      </div>
    );
  }

  if (!defense.can_manage) {
    return (
      <div className="p-6 font-comp-body text-sm text-comp-text-dim">
        Only the white cell runs defense scoring.{" "}
        <Link className="underline" href={`/events/${eventId}/board`}>
          Open the scoreboard
        </Link>
        .
      </div>
    );
  }

  const inSetup = defense.state === "setup";
  const publicUrl =
    defense.public_key && typeof window !== "undefined"
      ? `${window.location.origin}/scoreboard/${defense.public_key}`
      : null;

  return (
    <div className="p-6 space-y-6 max-w-6xl">
      <div>
        <Link
          href={`/events/${eventId}`}
          className="inline-flex items-center gap-1 font-comp-mono text-xs text-comp-text-dim hover:text-comp-text"
        >
          <ArrowLeft className="w-3 h-3" /> Back to the event
        </Link>
        <h1 className="font-comp-display text-2xl text-comp-text mt-2">
          Defense scoring: {defense.event_name}
        </h1>
        <p className="font-comp-body text-sm text-comp-text-dim mt-1">
          {STATE_WORDS[defense.state]} · {defense.teams.length} teams · {defense.rounds_scored} rounds scored
          {!defense.checker && " · the checker is not set up on this server"}
        </p>
      </div>

      {error && (
        <p className="font-comp-body text-sm text-destructive" role="alert">
          {error}
        </p>
      )}

      {/* 1. Setup */}
      <div id="setup" className="space-y-3">
        <SectionHead label="1. Setup" />
        <Panel>
          <PanelBody className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="path">Services come from this path</Label>
                <select
                  id="path"
                  value={pathId}
                  onChange={(e) => setPathId(e.target.value)}
                  className="w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text"
                >
                  <option value="">Choose a team path…</option>
                  {paths.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.title}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="minutes">Minutes per round</Label>
                <Input
                  id="minutes"
                  type="number"
                  min={1}
                  max={240}
                  value={minutes}
                  disabled={!inSetup}
                  onChange={(e) => setMinutes(e.target.value)}
                />
              </div>
            </div>

            <div className="space-y-2">
              <p className="font-comp-body text-sm text-comp-text-dim">
                Points per service per round. A service earns a quarter of its points for each check level it
                passes (ping, handshake, health, integrity).
              </p>
              <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-6">
                {Object.keys(weights).map((k) => (
                  <div key={k} className="space-y-1">
                    <Label htmlFor={`w-${k}`}>{k}</Label>
                    <Input
                      id={`w-${k}`}
                      type="number"
                      min={0}
                      max={1000}
                      value={weights[k]}
                      disabled={!inSetup}
                      onChange={(e) => setWeights({ ...weights, [k]: e.target.value })}
                    />
                  </div>
                ))}
              </div>
              {!inSetup && (
                <p className="font-comp-body text-xs text-comp-text-faint">
                  Round length and points are locked once the event starts.
                </p>
              )}
            </div>

            <Button size="sm" onClick={() => void saveSetup()} disabled={busy !== null}>
              {busy === "save" ? "Saving…" : "Save setup"}
            </Button>
          </PanelBody>
        </Panel>
      </div>

      {/* 1b. Names */}
      <div className="space-y-3">
        <SectionHead label="Score by DNS name" />
        <Panel>
          <PanelBody>
            <NamesSettings
              key={`${defense.score_by_name}-${JSON.stringify(defense.team_domains)}`}
              defense={defense}
              onSaved={(d) => setDefense(d)}
            />
          </PanelBody>
        </Panel>
      </div>

      {/* 2. Clock */}
      <div id="run" className="space-y-3">
        <SectionHead label="2. Run it" />
        <Panel>
          <PanelBody className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => void runDryRun()}
                disabled={busy !== null || !inSetup}
              >
                {busy === "dry" ? "Checking…" : "Dry run (not scored)"}
              </Button>
              {inSetup && (
                <Button
                  size="sm"
                  onClick={() =>
                    void act("start", () =>
                      api.startDefense(eventId, { grey_snapshot: greySnap, team_snapshots: teamSnaps }),
                    )
                  }
                  disabled={busy !== null || defense.teams.length === 0}
                >
                  {busy === "start" ? "Starting…" : "Start the event"}
                </Button>
              )}
              {defense.state === "running" && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void act("pause", () => api.pauseDefense(eventId))}
                  disabled={busy !== null}
                >
                  Pause
                </Button>
              )}
              {defense.state === "paused" && (
                <Button
                  size="sm"
                  onClick={() => void act("resume", () => api.resumeDefense(eventId))}
                  disabled={busy !== null}
                >
                  Resume
                </Button>
              )}
              {(defense.state === "running" || defense.state === "paused") && (
                <Button
                  size="sm"
                  variant="destructive"
                  onClick={() => void act("end", () => api.endDefense(eventId))}
                  disabled={busy !== null}
                >
                  End the event
                </Button>
              )}
              {defense.state === "ended" && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void act("freeze", () => api.refreezeDefense(eventId))}
                  disabled={busy !== null}
                  title="Copy the scores again, for example after scoring the last incident reports"
                >
                  {busy === "freeze" ? "Updating…" : "Update final scores"}
                </Button>
              )}
            </div>
            {defense.state === "ended" && defense.frozen_at && (
              <p className="font-comp-body text-xs text-comp-text-dim">
                Final scores, sides and team members were frozen {new Date(defense.frozen_at).toLocaleString()} and
                kept for Event history (Class › Progress). Sides are locked. Scored something late? Press Update
                final scores; the team members stay as they were at End.
              </p>
            )}
            {inSetup && (
              <div className="space-y-1 text-sm text-comp-text">
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={greySnap} onChange={(e) => setGreySnap(e.target.checked)} />
                  Save the grey first (greyctl snapshot)
                  {!defense.greyctl && <span className="text-comp-text-faint">· greyctl is not set up</span>}
                </label>
                <label className="flex items-center gap-2">
                  <input type="checkbox" checked={teamSnaps} onChange={(e) => setTeamSnaps(e.target.checked)} />
                  Snapshot every VM and container on each team&apos;s own Proxmox server
                </label>
              </div>
            )}
            {defense.start_report.length > 0 && (
              <details className="text-xs text-comp-text-dim">
                <summary className="cursor-pointer">
                  What Start did{defense.grey_snapshot ? ` (grey saved as ${defense.grey_snapshot})` : ""}
                </summary>
                <pre className="mt-2 whitespace-pre-wrap font-comp-mono">{defense.start_report.join("\n")}</pre>
              </details>
            )}
            <p className="font-comp-body text-xs text-comp-text-faint">
              Start sends the services to the checker and starts its clock. Only rounds the clock runs after
              Start count. A dry run and rounds run by hand never count.
            </p>

            {dryRun && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm font-comp-body">
                  <thead className="text-left text-comp-text-dim">
                    <tr>
                      <th className="py-1 pr-4">Team</th>
                      <th className="py-1 pr-4">Service</th>
                      <th className="py-1 pr-4">Address</th>
                      <th className="py-1 pr-4">Level</th>
                      <th className="py-1">What failed</th>
                    </tr>
                  </thead>
                  <tbody className="text-comp-text">
                    {dryRun.cells.map((c) => (
                      <tr key={`${c.team}-${c.service}`} className="border-t border-comp-line">
                        <td className="py-1 pr-4">{c.team}</td>
                        <td className="py-1 pr-4">{c.service}</td>
                        <td className="py-1 pr-4 font-comp-mono">{c.address ?? "—"}</td>
                        <td className="py-1 pr-4 font-comp-mono">
                          {c.level} / {c.max_level}
                        </td>
                        <td className="py-1 text-comp-text-dim">{c.problem || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {dryRun.left_out.length > 0 && (
                  <p className="mt-2 font-comp-body text-xs text-comp-text-faint">
                    Not in this event (left out): {dryRun.left_out.join(", ")}
                  </p>
                )}
              </div>
            )}
          </PanelBody>
        </Panel>
      </div>

      {/* 3. Scoreboard */}
      <div className="space-y-3">
        <SectionHead label="3. Scoreboard" />
        <Panel>
          <PanelBody className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                onClick={() => void act("board", () => api.setBoardVisible(eventId, !defense.board_visible))}
                disabled={busy !== null}
              >
                {defense.board_visible ? "Hide the scoreboard" : "Show the scoreboard"}
              </Button>
              <span className="font-comp-body text-sm text-comp-text-dim">
                {defense.board_visible
                  ? "Everyone can see the scoreboard."
                  : "Hidden: players and the public link see no scores. You still do."}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {publicUrl ? (
                <>
                  <code className="font-comp-mono text-xs text-comp-text bg-comp-panel-alt rounded px-2 py-1 break-all">
                    {publicUrl}
                  </code>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void navigator.clipboard?.writeText(publicUrl)}
                  >
                    Copy
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void act("link", () => api.setPublicLink(eventId, false))}
                    disabled={busy !== null}
                  >
                    Turn off the public link
                  </Button>
                </>
              ) : (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => void act("link", () => api.setPublicLink(eventId, true))}
                  disabled={busy !== null}
                >
                  Make a public link (no login)
                </Button>
              )}
            </div>
            <p className="font-comp-body text-xs text-comp-text-faint">
              The public link is for the big screen. It shows team names and scores, never what failed.
              Turning it off and on again makes a new link.
            </p>

            {board && <Scoreboard board={board} />}
          </PanelBody>
        </Panel>
      </div>

      {/* 4. Adjustments */}
      <div className="space-y-3">
        <SectionHead label="4. White cell score changes" count={adjustments.length} />
        <Panel>
          <PanelBody className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-[1fr_8rem_2fr_auto] items-end">
              <div className="space-y-1">
                <Label htmlFor="adj-team">Team</Label>
                <select
                  id="adj-team"
                  value={adjTeam}
                  onChange={(e) => setAdjTeam(e.target.value)}
                  className="w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text"
                >
                  <option value="">Choose…</option>
                  {defense.teams.map((t) => (
                    <option key={t.team_id} value={t.team_id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="adj-points">Points (+ or −)</Label>
                <Input
                  id="adj-points"
                  type="number"
                  value={adjPoints}
                  onChange={(e) => setAdjPoints(e.target.value)}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="adj-reason">Reason (everyone on the team sees it)</Label>
                <Input id="adj-reason" value={adjReason} onChange={(e) => setAdjReason(e.target.value)} />
              </div>
              <Button
                size="sm"
                onClick={() => void addAdjustment()}
                disabled={
                  busy !== null || !adjTeam || adjPoints.trim() === "" || adjReason.trim().length < 3
                }
              >
                Add
              </Button>
            </div>

            {adjustments.length > 0 && (
              <table className="w-full text-sm font-comp-body">
                <thead className="text-left text-comp-text-dim">
                  <tr>
                    <th className="py-1 pr-4">Team</th>
                    <th className="py-1 pr-4">Points</th>
                    <th className="py-1 pr-4">Reason</th>
                    <th className="py-1 pr-4">When</th>
                    <th className="py-1" />
                  </tr>
                </thead>
                <tbody className="text-comp-text">
                  {adjustments.map((a) => (
                    <tr key={a.id} className="border-t border-comp-line">
                      <td className="py-1 pr-4">{a.team_name}</td>
                      <td className="py-1 pr-4 font-comp-mono">
                        {a.points > 0 ? `+${a.points}` : a.points}
                      </td>
                      <td className="py-1 pr-4">{a.reason}</td>
                      <td className="py-1 pr-4 text-comp-text-dim">
                        {new Date(a.created_at).toLocaleString()}
                      </td>
                      <td className="py-1 text-right">
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void removeAdjustment(a.id)}
                          disabled={busy !== null}
                        >
                          Remove
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </PanelBody>
        </Panel>
      </div>

      {/* 5. Sides and red tokens */}
      <div className="space-y-3">
        <SectionHead label="5. Red and blue sides" />
        <Panel>
          <PanelBody>
            <SidesPanel eventId={defense.event_id} />
          </PanelBody>
        </Panel>
      </div>

      {/* 6. Flags and questions */}
      <div id="flags" className="space-y-3">
        <SectionHead label="6. Flags and questions" />
        <Panel>
          <PanelBody className="space-y-6">
            <CaptureRules key={defense.state} defense={defense} onSaved={(d) => {
              setDefense(d);
              void loadBoard();
            }} />
            <ObjectivesPanel defense={defense} />
            <SharingMap eventId={defense.event_id} live={defense.state === "running"} />
            <SubmissionLog eventId={defense.event_id} live={defense.state === "running"} />
          </PanelBody>
        </Panel>
      </div>

      {/* 7. Blue questions */}
      <div id="questions" className="space-y-3">
        <SectionHead label="7. Questions for blue" />
        <Panel>
          <PanelBody>
            <BlueQuestionsPanel defense={defense} />
          </PanelBody>
        </Panel>
      </div>

      {/* 8. Red */}
      <div className="space-y-3">
        <SectionHead label="8. Red team hits" />
        <Panel>
          <PanelBody>
            <RedPanel defense={defense} />
          </PanelBody>
        </Panel>
      </div>

      {/* 9. Injects */}
      <div className="space-y-3">
        <SectionHead label="9. Injects" />
        <Panel>
          <PanelBody>
            <InjectsPanel defense={defense} />
          </PanelBody>
        </Panel>
      </div>

      {/* 10. Incident reports */}
      <div className="space-y-3">
        <SectionHead label="10. Incident reports" />
        <Panel>
          <PanelBody>
            <IncidentsPanel defense={defense} />
          </PanelBody>
        </Panel>
      </div>

      {/* 11. Timeline */}
      {defense.state !== "setup" && (
        <div className="space-y-3">
          <SectionHead label="11. Timeline" />
          <Panel>
            <PanelBody>
              <TimelinePanel eventId={defense.event_id} live={defense.state === "running"} />
            </PanelBody>
          </Panel>
        </div>
      )}
    </div>
  );
}
