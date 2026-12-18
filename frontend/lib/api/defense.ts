// lib/api/defense.ts
//
// Defense events (CCDC-style scoring). Types mirror app/schemas/defense.py.

import { del, get, post, put } from "./client";

export type DefenseState = "setup" | "running" | "paused" | "ended";

export interface Defense {
  event_id: string;
  event_name: string;
  checker: boolean;
  state: DefenseState;
  path_id: string | null;
  round_minutes: number;
  weights: Record<string, number>;
  board_visible: boolean;
  public_key: string | null;
  started_at: string | null;
  ended_at: string | null;
  rounds_scored: number;
  teams: { team_id: string; name: string }[];
  can_manage: boolean;
}

export interface DefenseAdjustment {
  id: string;
  team_id: string;
  team_name: string;
  kind: string;
  points: number;
  reason: string;
  created_at: string;
}

export interface DryRun {
  round: number;
  cells: { team: string; service: string; address: string | null; level: number; max_level: number; problem: string }[];
  left_out: string[];
}

export interface BoardService {
  service: string;
  check_name: string;
  state: "up" | "partly" | "down";
  level: number;
  max_level: number;
  uptime: number;
  points: number;
  problem: string | null;
}

export interface BoardTeam {
  rank: number;
  team_id: string | null;
  name: string;
  score: number;
  service_points: number;
  adjustments: number;
  possible: number;
  percent: number;
  services: BoardService[];
}

export interface Board {
  event_id: string | null;
  event_name: string;
  state: DefenseState;
  rounds: number;
  round_minutes: number;
  visible: boolean;
  checker_error: string | null;
  updated_at: string;
  teams: BoardTeam[];
}

export interface TeamScore {
  event_id: string;
  event_name: string;
  state: DefenseState;
  board_visible: boolean;
  team: BoardTeam;
  history: {
    service: string;
    check_name: string;
    weight: number;
    rounds: { round: number; at: string; level: number; max_level: number; points: number; problem: string }[];
  }[];
  adjustments: DefenseAdjustment[];
}

export interface MyDefense {
  event_id: string;
  event_name: string;
  state: DefenseState;
  team_id: string;
  team_name: string;
  score: number;
  percent: number;
  rank: number | null;
  teams_in_event: number;
}

const base = (eventId: string) => `/api/events/${eventId}/defense`;

export const defenseApi = {
  getDefense: (eventId: string) => get<Defense>(base(eventId)),
  setDefense: (eventId: string, body: { path_id?: string; round_minutes?: number; weights?: Record<string, number> }) =>
    put<typeof body, Defense>(base(eventId), body),
  dryRun: (eventId: string) => post<Record<string, never>, DryRun>(`${base(eventId)}/dry-run`, {}),
  startDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/start`, {}),
  pauseDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/pause`, {}),
  resumeDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/resume`, {}),
  endDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/end`, {}),
  setBoardVisible: (eventId: string, visible: boolean) =>
    put<{ visible: boolean }, Defense>(`${base(eventId)}/board`, { visible }),
  setPublicLink: (eventId: string, on: boolean) =>
    post<{ on: boolean }, Defense>(`${base(eventId)}/public-link`, { on }),
  listAdjustments: (eventId: string) => get<DefenseAdjustment[]>(`${base(eventId)}/adjustments`),
  addAdjustment: (eventId: string, body: { team_id: string; points: number; reason: string }) =>
    post<typeof body, DefenseAdjustment>(`${base(eventId)}/adjustments`, body),
  deleteAdjustment: (eventId: string, id: string) => del<{ deleted: boolean }>(`${base(eventId)}/adjustments/${id}`),
  getBoard: (eventId: string) => get<Board>(`${base(eventId)}/board`),
  getTeamScore: (eventId: string, teamId: string) => get<TeamScore>(`${base(eventId)}/teams/${teamId}`),
  getMyDefense: () => get<MyDefense[]>("/api/me/defense"),
  getPublicBoard: (key: string) => get<Board>(`/api/public/scoreboard/${encodeURIComponent(key)}`),
};
