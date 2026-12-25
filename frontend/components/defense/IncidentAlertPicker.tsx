"use client";

// White cell: match an incident report to the range sensor alert that proves
// it. Lists the team's alerts within 30 minutes of when the team says it saw
// the attack (or when it sent the report).

import { useState } from "react";

import { api } from "@/lib/api";
import type { Incident } from "@/lib/api/defense";
import type { SensorAlert } from "@/lib/api/timeline";
import { Button } from "@/components/ui/button";

function label(a: SensorAlert): string {
  const time = new Date(a.at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });
  return `${time} ${a.signature} (${a.src} -> ${a.dst}${a.dport ? `:${a.dport}` : ""})`;
}

export function IncidentAlertPicker({ eventId, report }: { eventId: string; report: Incident }) {
  const [alerts, setAlerts] = useState<SensorAlert[] | null>(null);
  const [chosen, setChosen] = useState(report.alert_id ?? "");
  const [note, setNote] = useState<string | null>(null);

  async function open() {
    try {
      setAlerts(await api.listSensorAlerts(eventId, report.team_id, report.detected_at ?? report.submitted_at));
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Could not load alerts");
    }
  }

  async function save(value: string) {
    setChosen(value);
    try {
      await api.linkIncidentAlert(eventId, report.id, value || null);
      setNote(value ? "Matched." : "Match removed.");
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Could not save");
    }
  }

  if (alerts === null) {
    return (
      <div className="flex items-center gap-2 text-xs text-comp-text-dim">
        <Button size="sm" variant="ghost" onClick={() => void open()}>
          {report.alert_id ? "Change the IDS alert it matches" : "Match an IDS alert"}
        </Button>
        {note && <span>{note}</span>}
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-2 text-xs">
      {alerts.length === 0 && !report.alert_id ? (
        <span className="text-comp-text-dim">The range sensor saw no alerts for this team within 30 minutes.</span>
      ) : (
        <select
          value={chosen}
          onChange={(e) => void save(e.target.value)}
          className="max-w-full rounded border border-comp-line bg-comp-panel px-2 py-1.5 text-xs text-comp-text"
          aria-label="Matches IDS alert"
        >
          <option value="">No IDS alert matched</option>
          {alerts.map((a) => (
            <option key={a.id} value={a.id}>{label(a)}</option>
          ))}
        </select>
      )}
      {note && <span className="text-comp-text-dim">{note}</span>}
    </div>
  );
}
