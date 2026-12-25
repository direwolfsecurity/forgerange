// lib/api/timeline.ts
//
// The defense event timeline. Types mirror app/schemas/timeline.py.

import { get, post, put } from "./client";

export type TimelineKind = "service" | "red" | "beacon" | "alert" | "incident";
export type TimelineTone = "info" | "warn" | "bad" | "good";

export interface TimelineEntry {
  at: string;
  kind: TimelineKind;
  title: string;
  detail: string;
  tone: TimelineTone;
  ref_id: string | null;
  count: number;
  links: string[];
}

export interface SensorState {
  configured: boolean;
  error: string;
  pulled_until: string | null;
  networks: string[];
}

export interface Timeline {
  team_id: string;
  team_name: string;
  state: string;
  manager: boolean;
  teams: { id: string; name: string }[];
  sensor: SensorState;
  entries: TimelineEntry[];
  cut: boolean;
}

export interface SensorAlert {
  id: string;
  team_id: string | null;
  at: string;
  sid: number;
  signature: string;
  category: string;
  severity: number;
  src: string;
  sport: number | null;
  dst: string;
  dport: number | null;
  proto: string;
}

const base = (eventId: string) => `/api/events/${eventId}/defense`;

export const timelineApi = {
  getTimeline: (eventId: string, teamId?: string) =>
    get<Timeline>(`${base(eventId)}/timeline${teamId ? `?team_id=${encodeURIComponent(teamId)}` : ""}`),
  pullSensor: (eventId: string) => post<Record<string, never>, SensorState>(`${base(eventId)}/timeline/pull`, {}),
  listSensorAlerts: (eventId: string, teamId: string, around?: string, minutes = 30) => {
    const q = new URLSearchParams({ team_id: teamId, minutes: String(minutes) });
    if (around) q.set("around", around);
    return get<SensorAlert[]>(`${base(eventId)}/sensor-alerts?${q.toString()}`);
  },
  linkIncidentAlert: (eventId: string, reportId: string, alertId: string | null) =>
    put<{ alert_id: string | null }, { id: string; alert_id: string | null }>(
      `${base(eventId)}/incidents/${reportId}/alert`, { alert_id: alertId }),
};
