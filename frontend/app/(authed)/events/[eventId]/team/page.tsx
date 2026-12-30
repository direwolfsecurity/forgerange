"use client";

// A team's own page in a defense event: its score and where it comes from,
// the injects to answer, and the incident reports it writes when it finds red.
// What red did shows here only after the event ends.

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { api } from "@/lib/api";
import type { Incident, Inject, MyDefense, RedFinding, TeamScore } from "@/lib/api/defense";
import { Panel, PanelBody } from "@/components/competition/Panel";
import { SectionHead } from "@/components/competition/SectionHead";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { BlueQuestions } from "@/components/defense/BlueQuestions";
import { SubmitPanel } from "@/components/defense/SubmitPanel";
import { RedTeamView } from "@/components/defense/RedTeamView";
import { TimelinePanel } from "@/components/defense/TimelinePanel";

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "—";
}

function InjectCard({ eventId, teamId, inject, live, onDone }: {
  eventId: string; teamId: string; inject: Inject; live: boolean; onDone: () => void;
}) {
  const mine = inject.answers.find((a) => a.team_id === teamId);
  const [text, setText] = useState(mine?.answer ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const scored = mine?.score !== null && mine?.score !== undefined;

  async function send() {
    setBusy(true);
    setError(null);
    try {
      await api.answerInject(eventId, inject.id, teamId, text);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send it");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel>
      <PanelBody className="space-y-3">
        <div>
          <p className="font-semibold">{inject.title}</p>
          <p className="text-xs text-comp-text-dim">
            {inject.points} points · out {when(inject.released_at)}
            {inject.due_at && ` · due ${when(inject.due_at)}`}
          </p>
        </div>
        {inject.body && <p className="text-sm whitespace-pre-wrap">{inject.body}</p>}
        {scored ? (
          <div className="text-sm space-y-1">
            <p className="whitespace-pre-wrap text-comp-text-dim">{mine?.answer}</p>
            <p>
              Scored <span className="font-comp-mono">{mine?.score}</span> of {inject.points}
              {mine?.feedback && `: ${mine.feedback}`}
            </p>
          </div>
        ) : (
          <>
            <Textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} disabled={!live}
                      placeholder="Your team's answer" />
            <div className="flex items-center gap-3">
              <Button size="sm" onClick={() => void send()} disabled={busy || !live || !text.trim()}>
                {mine ? "Change our answer" : "Send our answer"}
              </Button>
              {mine && (
                <span className="text-xs text-comp-text-dim">
                  Sent {when(mine.submitted_at)}
                  {mine.late && <span className="text-comp-signal"> · late</span>}. You can change it until it is scored.
                </span>
              )}
            </div>
          </>
        )}
        {error && <p className="text-xs text-destructive">{error}</p>}
      </PanelBody>
    </Panel>
  );
}

function IncidentForm({ eventId, teamId, onDone }: { eventId: string; teamId: string; onDone: () => void }) {
  const [title, setTitle] = useState("");
  const [target, setTarget] = useState("");
  const [technique, setTechnique] = useState("");
  const [detected, setDetected] = useState("");
  const [summary, setSummary] = useState("");
  const [actions, setActions] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      await api.addIncident(eventId, {
        team_id: teamId, title: title.trim(), target: target.trim(), technique_id: technique.trim(),
        summary, actions, detected_at: detected ? new Date(detected).toISOString() : undefined,
      });
      setTitle("");
      setTarget("");
      setTechnique("");
      setDetected("");
      setSummary("");
      setActions("");
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send it");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-1">
          <Label htmlFor="ir-title">What happened, in a few words</Label>
          <Input id="ir-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="SSH password guessing on www" />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ir-when">When you noticed it</Label>
          <Input id="ir-when" type="datetime-local" value={detected} onChange={(e) => setDetected(e.target.value)} />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ir-target">Which server (name or address)</Label>
          <Input id="ir-target" value={target} onChange={(e) => setTarget(e.target.value)} placeholder="www, 10.9.9.80" />
        </div>
        <div className="space-y-1">
          <Label htmlFor="ir-tech">ATT&amp;CK technique, if you know it</Label>
          <Input id="ir-tech" value={technique} onChange={(e) => setTechnique(e.target.value)} placeholder="T1110.001" />
        </div>
      </div>
      <div className="space-y-1">
        <Label htmlFor="ir-summary">What you saw (logs, times, addresses)</Label>
        <Textarea id="ir-summary" rows={5} value={summary} onChange={(e) => setSummary(e.target.value)} />
      </div>
      <div className="space-y-1">
        <Label htmlFor="ir-actions">What you did about it</Label>
        <Textarea id="ir-actions" rows={3} value={actions} onChange={(e) => setActions(e.target.value)} />
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <Button size="sm" onClick={() => void send()} disabled={busy || !title.trim() || summary.trim().length < 10}>
        Send the report
      </Button>
    </div>
  );
}

export default function EventTeamPage() {
  const { eventId } = useParams<{ eventId: string }>();
  const [mine, setMine] = useState<MyDefense[] | null>(null);
  const [teamId, setTeamId] = useState<string>("");
  const [score, setScore] = useState<TeamScore | null>(null);
  const [injects, setInjects] = useState<Inject[]>([]);
  const [reports, setReports] = useState<Incident[]>([]);
  const [red, setRed] = useState<RedFinding[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getMyDefense()
      .then((all) => {
        const here = (all ?? []).filter((d) => d.event_id === eventId);
        setMine(here);
        if (here.length > 0) setTeamId(here[0].team_id);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load your team"));
  }, [eventId]);

  const load = useCallback(async () => {
    if (!teamId) return;
    try {
      const s = await api.getTeamScore(eventId, teamId);
      setScore(s);
      const [i, r] = await Promise.all([api.listInjects(eventId), api.listIncidents(eventId)]);
      setInjects(i);
      setReports(r.filter((x) => x.team_id === teamId));
      setRed(s.state === "ended" ? (await api.listRed(eventId).catch(() => [])).filter((h) => h.team_id === teamId) : []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load");
    }
  }, [eventId, teamId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (mine && mine.length === 0) {
    return (
      <div className="p-6 text-sm text-comp-text-dim">
        You are not on a team in this event, or it has not started.{" "}
        <Link className="underline" href={`/events/${eventId}/board`}>Open the scoreboard</Link>.
      </div>
    );
  }

  const live = score?.state === "running" || score?.state === "paused";
  const t = score?.team;
  const isRed = t?.side === "red";

  return (
    <div className="p-6 space-y-6 max-w-5xl">
      <div>
        <Link href={`/events/${eventId}/board`}
              className="inline-flex items-center gap-1 font-comp-mono text-xs text-comp-text-dim hover:text-comp-text">
          <ArrowLeft className="w-3 h-3" /> Scoreboard
        </Link>
        <h1 className="font-comp-display text-2xl text-comp-text mt-2">
          {score?.event_name ?? "Defense event"}{t ? `: ${t.name}` : ""}
        </h1>
        {mine && mine.length > 1 && (
          <select value={teamId} onChange={(e) => setTeamId(e.target.value)}
                  className="mt-2 rounded border border-comp-line bg-comp-panel px-2 py-1 text-sm text-comp-text">
            {mine.map((m) => (
              <option key={m.team_id} value={m.team_id}>{m.team_name}</option>
            ))}
          </select>
        )}
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {t && (
        <Panel>
          <PanelBody className="flex flex-wrap items-baseline justify-between gap-4">
            <div>
              <p className="font-comp-mono text-4xl text-comp-text">{Math.round(t.score)}</p>
              <p className="text-xs text-comp-text-dim">
                {score?.board_visible && t.rank ? `Place ${t.rank} · ` : ""}
                {isRed ? "red team" : `${Math.round(t.percent)}% of service points`}
              </p>
            </div>
            {isRed ? (
              <ul className="text-sm space-y-0.5 text-right">
                <li>Flags, beacons &amp; claims <span className="font-comp-mono">+{Math.round(t.red_earned)}</span></li>
                {t.adjustments !== 0 && (
                  <li>White cell <span className="font-comp-mono">{t.adjustments > 0 ? "+" : ""}{Math.round(t.adjustments)}</span></li>
                )}
              </ul>
            ) : (
              <ul className="text-sm space-y-0.5 text-right">
                <li>Services <span className="font-comp-mono">+{Math.round(t.service_points)}</span></li>
                <li>Injects <span className="font-comp-mono">+{Math.round(t.injects)}</span></li>
                <li>Incident reports <span className="font-comp-mono">+{Math.round(t.incidents)}</span></li>
                {t.questions > 0 && (
                  <li>Questions <span className="font-comp-mono">+{Math.round(t.questions)}</span></li>
                )}
                {t.red_earned > 0 && (
                  <li>Captures <span className="font-comp-mono">+{Math.round(t.red_earned)}</span></li>
                )}
                <li>Red team <span className="font-comp-mono">−{Math.round(t.red)}</span></li>
                {t.adjustments !== 0 && (
                  <li>White cell <span className="font-comp-mono">{t.adjustments > 0 ? "+" : ""}{Math.round(t.adjustments)}</span></li>
                )}
              </ul>
            )}
          </PanelBody>
        </Panel>
      )}

      {teamId && score && !isRed && (
        <BlueQuestions key={`q${teamId}${score.state}`} eventId={eventId} teamId={teamId} onScored={() => void load()} />
      )}

      {teamId && score && score.state !== "setup" && (
        <SubmitPanel key={teamId} eventId={eventId} teamId={teamId} running={score.state === "running"}
                     onScored={() => void load()} />
      )}

      {isRed ? (
        <RedTeamView eventId={eventId} live={!!live} />
      ) : (
      <>
      <div className="space-y-3">
        <SectionHead label="Injects" count={injects.length} />
        {injects.length === 0 ? (
          <p className="text-sm text-comp-text-dim">No injects yet. They appear here when the white cell sends them.</p>
        ) : (
          injects.map((inj) => (
            <InjectCard key={inj.id} eventId={eventId} teamId={teamId} inject={inj} live={!!live} onDone={() => void load()} />
          ))
        )}
      </div>

      <div className="space-y-3">
        <SectionHead label="Incident reports" count={reports.length} />
        {live && teamId && (
          <Panel>
            <PanelBody>
              <IncidentForm eventId={eventId} teamId={teamId} onDone={() => void load()} />
            </PanelBody>
          </Panel>
        )}
        {reports.map((r) => (
          <Panel key={r.id}>
            <PanelBody className="space-y-1 text-sm">
              <p className="font-semibold">
                {r.title} <span className="font-normal text-xs text-comp-text-dim">{when(r.submitted_at)}</span>
              </p>
              <p className="whitespace-pre-wrap text-comp-text-dim">{r.summary}</p>
              <p>
                {r.score === null ? "Not scored yet" : `Scored ${r.score} of ${r.max_points}`}
                {r.feedback && `: ${r.feedback}`}
              </p>
            </PanelBody>
          </Panel>
        ))}
      </div>

      {score?.state === "ended" && (
        <div className="space-y-3">
          <SectionHead label="Your timeline" />
          <Panel>
            <PanelBody>
              <TimelinePanel eventId={eventId} />
            </PanelBody>
          </Panel>
        </div>
      )}

      {score?.state === "ended" && (
        <div className="space-y-3">
          <SectionHead label="What red did to you" count={red.length} />
          {red.length === 0 ? (
            <p className="text-sm text-comp-text-dim">Red got nothing that counted against your team.</p>
          ) : (
            <Panel>
              <PanelBody>
                <ul className="text-sm space-y-1">
                  {red.map((h) => (
                    <li key={h.id} className={h.status === "dismissed" ? "opacity-50" : ""}>
                      {when(h.happened_at)} · <span className="font-comp-mono">{h.technique_id || "—"}</span>{" "}
                      {h.technique_name || h.note} {h.target && `on ${h.target}`}
                      {h.status === "counted" ? ` (−${h.points})` : " (not counted)"}
                    </li>
                  ))}
                </ul>
              </PanelBody>
            </Panel>
          )}
        </div>
      )}
      </>
      )}
    </div>
  );
}
