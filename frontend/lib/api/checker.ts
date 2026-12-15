// lib/api/checker.ts
//
// Admin > Range > Service checker. ForgeRange talks to the checker (range
// repo, assets/white/checker); the browser only talks to ForgeRange.
// Types mirror app/routes/checker.py and the checker's /v1 answers.

import { get, post } from "./client";

export interface CheckerClock {
  running: boolean;
  round: number;
  round_minutes: number;
  next_at?: string | null;
  last_round_at?: string | null;
}

export interface CheckerCell {
  level: number;
  max_level: number;
}

export interface CheckerBoard {
  round: number;
  started: string;
  teams: string[];
  services: string[];
  cells: Record<string, Record<string, CheckerCell>>;
}

export interface CheckerOverview {
  configured: boolean;
  error: string | null;
  status: { healthy: boolean; items: { name: string; state: string; detail?: string }[] } | null;
  info: {
    version: string;
    clock: CheckerClock;
    teams: number;
    services: number;
    services_loaded_at: string | null;
    services_without_check_file: string[];
    missing_plugins: string[];
  } | null;
  board: CheckerBoard | null;
}

export interface CheckerSendResult {
  teams: number;
  services: number;
  markers: number;
  left_out: string[];
}

export interface CheckerStep {
  plugin: string;
  state: string;
  output: string;
}

export interface CheckerLevel {
  level: number;
  name: string;
  state: string;
  detail: string;
  steps: CheckerStep[];
}

export interface CheckerResult {
  team: string;
  service: string;
  address: string | null;
  source: string;
  level: number;
  max_level: number;
  levels: CheckerLevel[];
  waiting?: string;
}

export interface CheckerRound {
  round: number;
  started: string;
  results: CheckerResult[];
}

export const checkerApi = {
  getChecker: () => get<CheckerOverview>("/api/checker"),
  sendCheckerServices: (path_id: string) =>
    post<{ path_id: string }, CheckerSendResult>("/api/checker/services", { path_id }),
  setCheckerClock: (running: boolean, round_minutes?: number) =>
    post<{ running: boolean; round_minutes?: number }, CheckerClock>("/api/checker/clock", { running, round_minutes }),
  runCheckerRound: () => post<Record<string, never>, { round: number; results: number }>("/api/checker/rounds", {}),
  getCheckerRound: () => get<CheckerRound>("/api/checker/rounds/latest"),
};
