"use client";

// White cell: the teams' incident reports. Score each one (up to the event's
// incident points) and match it to the red hit it describes.

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Defense, Incident, RedFinding } from "@/lib/api/defense";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { IncidentAlertPicker } from "@/components/defense/IncidentAlertPicker";

function Report({ eventId, report, hits, onDone }: {
  eventId: string; report: Incident; hits: RedFinding[]; onDone: () => void;
}) {
  const [score, setScore] = useState(report.score === null ? "" : String(report.score));
  const [feedback, setFeedback] = useState(report.feedback);
  const [finding, setFinding] = useState(report.finding_id ?? "");
  const [error, setError] = useState<string | null>(null);
  const mine = hits.filter((h) => h.team_id === report.team_id);

  async function save() {
    setError(null);
    try {
      await api.scoreIncident(eventId, report.id, {
        score: score.trim() === "" ? null : Number(score), feedback, finding_id: finding || null,
      });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    }
  }

  return (
    <div className="rounded border border-comp-line p-3 space-y-2">
      <p className="font-semibold">
        {report.team_name}: {report.title}{" "}
        <span className="font-normal text-xs text-comp-text-dim">
          {new Date(report.submitted_at).toLocaleString()}
          {report.technique_id && ` · ${report.technique_id}`}
          {report.target && ` · ${report.target}`}
        </span>
      </p>
      <p className="text-sm whitespace-pre-wrap">{report.summary}</p>
      {report.actions && <p className="text-sm whitespace-pre-wrap text-comp-text-dim">What they did: {report.actions}</p>}
      <div className="grid gap-2 sm:grid-cols-[7rem_14rem_1fr_auto] items-end">
        <Input
          type="number"
          min={0}
          max={report.max_points}
          placeholder={`0–${report.max_points}`}
          value={score}
          onChange={(e) => setScore(e.target.value)}
          aria-label="Score"
        />
        <select
          value={finding}
          onChange={(e) => setFinding(e.target.value)}
          className="rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-sm text-comp-text"
          aria-label="Matches red hit"
        >
          <option value="">No red hit matched</option>
          {mine.map((h) => (
            <option key={h.id} value={h.id}>
              {new Date(h.happened_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}{" "}
              {h.technique_id} {h.target}
            </option>
          ))}
        </select>
        <Input placeholder="Feedback the team sees" value={feedback} onChange={(e) => setFeedback(e.target.value)} />
        <Button size="sm" variant="outline" onClick={() => void save()}>
          {report.score === null ? "Score" : "Change"}
        </Button>
      </div>
      <IncidentAlertPicker eventId={eventId} report={report} />
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

export function IncidentsPanel({ defense }: { defense: Defense }) {
  const eventId = defense.event_id;
  const [reports, setReports] = useState<Incident[]>([]);
  const [hits, setHits] = useState<RedFinding[]>([]);

  const load = useCallback(async () => {
    try {
      const [r, h] = await Promise.all([api.listIncidents(eventId), api.listRed(eventId).catch(() => [])]);
      setReports(r);
      setHits(h);
    } catch {
      setReports([]);
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (reports.length === 0) {
    return <p className="text-sm text-comp-text-dim">No incident reports yet. Teams write them on their event page.</p>;
  }
  return (
    <div className="space-y-3">
      {reports.map((r) => (
        <Report key={r.id} eventId={eventId} report={r} hits={hits} onDone={() => void load()} />
      ))}
    </div>
  );
}
