// lib/api/operations.ts
//
// Range > Running now and Range > Logs (app/routes/operations.py).

import { API_BASE, get, post } from "./client";
import type { PracticeConsoleTicket, SolveProfile } from "./practice";

export interface RunningServer {
  id: string;
  name: string;
  ip: string;
  role: "practice" | "infrastructure" | "red" | "blue";
  practice: boolean;
  labs_running: number;
  labs_starting: number;
  labs_stopping: number;
  max_labs: number;
  bridges: number;
  sessions: number;
  max_sessions: number;
}

export interface RunningLab {
  id: string;
  handle: string;
  lab: string;
  level: number;
  /** What this run is played against, with the moved port (teachers only). */
  environment: string;
  state: "queued" | "starting" | "running" | "stopping";
  server: string | null;
  node_id: string | null;
  bridge: string | null;
  machines: { id: string; role: string; vmid: number | null }[];
  progress: string;
  created_at: string;
  ready_at: string | null;
  expires_at: string | null;
  extended: boolean;
  stop_requested: boolean;
  score: number;
  total_points: number;
  answered: number;
  questions: number;
  hints: number;
  tries: number;
}

export interface RunningSession {
  id: string;
  handle: string;
  experience: string;
  state: string;
  server: string | null;
  node_id: string | null;
  created_at: string;
  started_at: string | null;
}

export interface Running {
  at: string;
  servers: RunningServer[];
  labs: RunningLab[];
  queued_labs: number;
  sessions: RunningSession[];
}

export type LogKind = "lab" | "session" | "admin";

export interface LogLine {
  id: string;
  at: string;
  kind: LogKind;
  what: string;
  handle: string | null;
  server: string | null;
  where: string | null;
  state: string | null;
  ok: boolean;
  detail: string;
  /** Lab lines of labs that got going. */
  score?: number | null;
  total_points?: number | null;
  /** Lab lines: the run, and what the lab sensor saw (null: nothing yet). */
  run_id?: string;
  profile?: SolveProfile | null;
}

export interface LogQuery {
  hours: number;
  kind?: LogKind | "";
  server?: string;
  handle?: string;
  failed?: boolean;
}

function logParams(q: LogQuery, extra: Record<string, string> = {}): string {
  const params = new URLSearchParams({ hours: String(q.hours), ...extra });
  if (q.kind) params.set("kind", q.kind);
  if (q.server) params.set("server", q.server);
  if (q.handle) params.set("handle", q.handle);
  if (q.failed) params.set("failed", "true");
  return params.toString();
}

export const operationsApi = {
  getRunning: () => get<Running>("/api/operations/running"),
  adminStopLab: (runId: string) => post<undefined, RunningLab>(`/api/operations/labs/${runId}/stop`, undefined),
  adminExtendLab: (runId: string) => post<undefined, RunningLab>(`/api/operations/labs/${runId}/extend`, undefined),
  adminStopServerLabs: (nodeId: string) =>
    post<undefined, { stopped: number }>(`/api/operations/servers/${nodeId}/stop-labs`, undefined),
  /** The teacher's own Kali screen of a running lab (the student stays connected). */
  openAdminConsole: (runId: string) =>
    post<undefined, PracticeConsoleTicket>(`/api/operations/labs/${runId}/console`, undefined),
  getLog: (q: LogQuery) => get<{ lines: LogLine[]; limit: number }>(`/api/operations/log?${logParams(q)}`),
  /** A plain link: the browser downloads the CSV with the session cookie. */
  logCsvUrl: (q: LogQuery) => `${API_BASE}/api/operations/log?${logParams(q, { format: "csv" })}`,
};
