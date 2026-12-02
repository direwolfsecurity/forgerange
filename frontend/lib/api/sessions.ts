// frontend/lib/api/sessions.ts

import { API_BASE, get, post } from "./client";

export type SessionState =
  | "queued"
  | "starting"
  | "running"
  | "stopping"
  | "stopped"
  | "error";

export type SessionStart = {
  session_id: string;
  state: SessionState;
  queue_position: number;
};

export type VMProgress = {
  role: string;
  provision_state: string;
};

export type ConsoleInfo = {
  ws_path: string;
  hint: string;
};

export type SessionStatus = {
  session_id: string;
  state: SessionState;
  queue_position?: number | null;
  vm_progress?: VMProgress[] | null;
  console?: ConsoleInfo | null;
};

/**
 * Absolute ws:// or wss:// URL for a console ws_path, relative to the API's
 * own origin. An empty API_BASE means the API is on this same site (behind
 * nginx), so the page's own origin is the API's origin.
 */
export function buildConsoleWsUrl(wsPath: string): string {
  const apiUrl = new URL(API_BASE || window.location.origin);
  const scheme = apiUrl.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${apiUrl.host}${wsPath}`;
}

export const sessionsApi = {
  startSession: (experienceId: string) =>
    post<{ experience_id: string }, SessionStart>("/api/sessions/", {
      experience_id: experienceId,
    }),

  getSessionStatus: (sessionId: string) =>
    get<SessionStatus>(`/api/sessions/${sessionId}/status`),
};
