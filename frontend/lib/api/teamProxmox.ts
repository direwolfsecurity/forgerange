// lib/api/teamProxmox.ts
//
// Admin -> Proxmox -> Team servers: "Check permissions"
// (app/routes/team_proxmox.py). It only reads the server.

import { get, post } from "./client";

export interface TeamServer {
  asset_id: string;
  name: string;
  address: string | null;
  team_name: string | null;
  saved_login: string | null;
}

export type FindingLevel = "ok" | "fix" | "look" | "unknown";
export type FindingArea = "server" | "accounts" | "permissions" | "network" | "guests" | "storage";

export interface LockdownReport {
  node: string;
  version: string;
  login: string;
  locked: boolean;
  findings: { level: FindingLevel; area: FindingArea; text: string }[];
  accounts: {
    userid: string;
    enabled: boolean;
    groups: string[];
    tokens: string[];
    admin: boolean;
    kind: "root" | "forgerange" | "instructor" | "admin" | "team" | "other";
  }[];
  grants: { path: string; type: string; who: string; role: string; propagate: boolean; expected: boolean }[];
  guests: {
    vmid: number;
    name: string;
    kind: "VM" | "container";
    status: string;
    template: boolean;
    pool: string;
    cards: { card: string; bridge: string; tag: number | null }[] | null;
    agent: boolean | null;
  }[];
}

export type CheckResult =
  | { status: "done"; report: LockdownReport }
  | { status: "needs_login"; reason: string };

/** Leave it all out to use the saved login. */
export interface CheckLogin {
  username?: string;
  password?: string;
  fingerprint?: string;
}

export const teamProxmoxApi = {
  listTeamServers: () => get<TeamServer[]>("/api/team-proxmox/servers"),
  checkTeamServer: (assetId: string, login: CheckLogin = {}) =>
    post<CheckLogin, CheckResult>(`/api/team-proxmox/servers/${assetId}/check`, login),
};
