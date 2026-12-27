// lib/api/teamProxmox.ts
//
// Admin -> Proxmox -> Team servers (app/routes/team_proxmox.py): "Check
// permissions" only reads the server; "Lock down" makes the changes it listed.

import { get, post } from "./client";

export interface TeamServer {
  asset_id: string;
  name: string;
  address: string | null;
  team_name: string | null;
  saved_login: string | null;
  /** Students sign in to it through ForgeRange. */
  one_login: boolean;
  /** The program that puts event flags on its boxes. silent: it stopped calling. old: it needs an update. */
  flag_helper: "none" | "silent" | "old" | "ok";
  /** What to do next with it. lock_again: One login changed after the last lockdown.
   *  back_up: locked down before the backup server was ready for it. */
  next: "set_up" | "lock_again" | "back_up" | "team" | "one_login" | "ready";
}

export type FindingLevel = "ok" | "fix" | "look" | "unknown";
export type FindingArea = "server" | "accounts" | "permissions" | "network" | "guests" | "storage" | "backups";

export interface LockdownReport {
  node: string;
  version: string;
  login: string;
  locked: boolean;
  findings: { level: FindingLevel; area: FindingArea; text: string; by_hand: boolean }[];
  accounts: {
    userid: string;
    enabled: boolean;
    groups: string[];
    tokens: string[];
    admin: boolean;
    kind: "root" | "forgerange" | "instructor" | "admin" | "helper" | "team" | "other";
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

/** What "Lock down" would do. */
export interface LockdownPlan {
  key: string;
  steps: string[];
  by_hand: string[];
  blocked: string;
}

export interface LockdownResult {
  done: string[];
  failed: string;
  error: string;
  not_run: string[];
  /** Shown once; ForgeRange keeps no copy. sure = false: the account may not have been made. */
  passwords: { account: string; password: string; sure: boolean }[];
  report: LockdownReport | null;
}

export type CheckResult =
  | { status: "done"; report: LockdownReport; plan: LockdownPlan }
  | { status: "needs_login"; reason: string };

/** Leave it all out to use the saved login. */
export interface CheckLogin {
  username?: string;
  password?: string;
  fingerprint?: string;
}

export interface LockBody {
  username: string;
  password: string;
  fingerprint: string;
  plan: string;
}

/** error set: it could not be turned on, and command is what usually fixes it. */
export interface OneLoginResult {
  on: boolean;
  error: string;
  command: string;
}

export interface OneLoginBody {
  username: string;
  password: string;
  fingerprint: string;
  /** This site's own https:// address, as browsers and the server reach it. Only to turn on. */
  site?: string;
  /** Confirmed SSH host key: ForgeRange then makes the server trust the range when it doesn't yet. */
  ssh_fingerprint?: string;
}

export interface FlagHelperBody {
  password: string;
  /** Confirmed SSH host key. */
  ssh_fingerprint: string;
  /** This site's own https:// address, as the server reaches it. */
  site: string;
}

/** A team server that Add server puts in the list. */
export interface NewTeamServer {
  ip: string;
  name: string;
  team_id?: string;
}

export interface NewTeamServerLogin extends NewTeamServer {
  username: string;
  password: string;
  fingerprint: string;
}

/** What setup would do. in_use: it has VMs or accounts already. */
export interface TeamServerLook {
  node: string;
  version: string;
  in_use: boolean;
  guests: number;
  bridge: { missing: boolean; cards: string[] };
  report: LockdownReport;
  plan: LockdownPlan;
}

export interface TeamServerStarted {
  asset_id: string;
  name: string;
  done: string[];
  error: string;
}

/** Names of what the server downloads now, had already, or could not get (with the reason). */
export interface TeamServerDownloads {
  started: string[];
  already: string[];
  failed: string[];
}

/** One of the range's own servers: practice, grey, red, or the backup server ("backup"). */
export interface StaffServer {
  id: string;
  asset_id: string | null;
  name: string;
  address: string | null;
  port: number;
  role: "practice" | "infrastructure" | "red" | "backup";
  one_login: boolean;
}

export const teamProxmoxApi = {
  listStaffServers: () => get<StaffServer[]>("/api/staff-servers"),
  turnOnStaffLogin: (id: string, body: OneLoginBody) =>
    post<OneLoginBody, OneLoginResult>(`/api/staff-servers/${id}/one-login`, body),
  turnOffStaffLogin: (id: string, body: OneLoginBody) =>
    post<OneLoginBody, OneLoginResult>(`/api/staff-servers/${id}/one-login/off`, body),

  /** Asks for your ForgeRange password again. The address signs you in, for two minutes. */
  openAsInstructor: (assetId: string, password: string, code: string) =>
    post<{ password: string; code: string }, { url: string }>(`/api/proxmox-signin/instructor/${assetId}`, {
      password,
      code,
    }),

  listTeamServers: () => get<TeamServer[]>("/api/team-proxmox/servers"),
  checkTeamServer: (assetId: string, login: CheckLogin = {}) =>
    post<CheckLogin, CheckResult>(`/api/team-proxmox/servers/${assetId}/check`, login),
  lockTeamServer: (assetId: string, body: LockBody) =>
    post<LockBody, LockdownResult>(`/api/team-proxmox/servers/${assetId}/lock`, body),
  lookAtTeamServer: (body: NewTeamServerLogin & { one_login: boolean }) =>
    post<NewTeamServerLogin & { one_login: boolean }, TeamServerLook>("/api/team-proxmox/setup/look", body),
  justAddTeamServer: (body: NewTeamServer) =>
    post<NewTeamServer, { asset_id: string; name: string }>("/api/team-proxmox/setup/add", body),
  startTeamServer: (body: NewTeamServerLogin & { bridge_card?: string }) =>
    post<NewTeamServerLogin & { bridge_card?: string }, TeamServerStarted>("/api/team-proxmox/setup/start", body),
  downloadToTeamServer: (body: NewTeamServerLogin & { kali: boolean }) =>
    post<NewTeamServerLogin & { kali: boolean }, TeamServerDownloads>("/api/team-proxmox/setup/downloads", body),
  installFlagHelper: (assetId: string, body: FlagHelperBody) =>
    post<FlagHelperBody, { installed: boolean; error: string }>(`/api/team-proxmox/servers/${assetId}/flag-helper`, body),
  turnOnOneLogin: (assetId: string, body: OneLoginBody) =>
    post<OneLoginBody, OneLoginResult>(`/api/team-proxmox/servers/${assetId}/one-login`, body),
  turnOffOneLogin: (assetId: string, body: OneLoginBody) =>
    post<OneLoginBody, OneLoginResult>(`/api/team-proxmox/servers/${assetId}/one-login/off`, body),
};
