// lib/api/greyctl.ts
//
// Admin > Range > Grey control: greyctl, the range control server, through
// ForgeRange (app/routes/greyctl.py). The browser never talks to greyctl.

import { get, post } from "./client";

export interface GreySnapshot {
  name: string;
  saved_at?: string;
  note?: string;
  teams?: number;
  registrar_domains?: number;
  mqtt_mode?: string;
}

export interface GreyOverview {
  configured: boolean;
  url: string | null;
  error: string | null;
  health: { ok: boolean; version: string; tls: boolean } | null;
  info: {
    version: string;
    teams: string[];
    domains: string[];
    exercises: string[];
    changed_at: string | null;
    snapshots: string[];
    zero_saved: boolean;
    targets: Record<string, string>;
  } | null;
  snapshots: GreySnapshot[];
  exercises: { tag: string; teams: string[]; domains: string[]; before_snapshot: boolean }[];
  mqtt: { mode: string; anonymous_read: string; tls?: string; service?: string } | null;
  mirror: { offline: string; service?: string; cache?: string } | null;
}

export interface GreyChange {
  report: string[];
  overview: GreyOverview;
}

export const greyctlApi = {
  greyOverview: () => get<GreyOverview>("/api/range/greyctl"),
  greySaveSnapshot: (name: string, note: string) =>
    post<{ name: string; note: string }, GreyChange>("/api/range/greyctl/snapshots", { name, note }),
  greyRestoreSnapshot: (name: string) =>
    post<Record<string, never>, GreyChange>(`/api/range/greyctl/snapshots/${encodeURIComponent(name)}/restore`, {}),
  greySetMqtt: (body: { mode?: "open" | "secure"; anonymous_read?: "yes" | "no" }) =>
    post<typeof body, GreyChange>("/api/range/greyctl/mqtt", body),
  greyClearMqtt: () => post<Record<string, never>, GreyChange>("/api/range/greyctl/mqtt/clear", {}),
  greySetMirror: (offline: "yes" | "no") =>
    post<{ offline: string }, GreyChange>("/api/range/greyctl/mirror", { offline }),
  greyApply: () => post<Record<string, never>, GreyChange>("/api/range/greyctl/apply", {}),
};
