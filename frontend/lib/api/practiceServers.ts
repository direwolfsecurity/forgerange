// lib/api/practiceServers.ts
//
// Admin -> Proxmox: set up a practice server with the root password typed once
// (app/routes/practice_servers.py), and the backup server that carries the lab
// templates between practice servers.

import { get, post, put, del } from "./client";

export interface SetupJob {
  id: string;
  ip: string;
  state: "running" | "done" | "failed";
  lines: string[];
  error: string | null;
  node_id: string | null;
  templates: Record<string, "here" | "restored" | "missing">;
}

export interface BackupServerInfo {
  configured: boolean;
  server?: string;
  port?: number;
  datastore?: string;
  username?: string;
  fingerprint?: string;
  updated_at?: string;
  /** ForgeRange can connect the teams' servers to it. False: connect it again. */
  teams_ready?: boolean;
}

export interface BackupServerUsage {
  total: number;
  used: number;
  avail: number;
  /** Unix time. In the past: it isn't filling up. Null: too early to say. */
  full_at: number | null;
  sections: { section: string; server: string; guests: number; newest: number | null }[];
}

export interface PracticeSetupBody {
  ip: string;
  name?: string;
  username: string;
  password: string;
  fingerprint: string;
  // Running setup again on a server ForgeRange has: keep its own settings.
  bridge_first?: number;
  bridge_count?: number;
  max_labs?: number;
  max_starting?: number;
}

export interface BackupLoginBody {
  ip: string;
  port: number;
  username: string;
  password: string;
  fingerprint: string;
}

export interface NewDatastore {
  name: string;
  kind: "folder" | "disk";
  path?: string;
  disk?: string;
}

export interface BackupConnectBody extends BackupLoginBody {
  datastore?: string;
  create?: NewDatastore;
}

export interface BackupServerLook {
  version: string;
  datastores: string[];
  disks: { name: string; size: number; model: string; type: string }[];
}

export interface BackupConnectResult extends BackupServerInfo {
  lines: string[];
  new_token: boolean;
}

export interface BackupServerBody {
  server: string;
  port: number;
  datastore: string;
  username: string;
  secret?: string;
  fingerprint: string;
}

export interface PracticeLabRow {
  id: string;
  handle: string;
  lab: string;
  level: number;
  state: "queued" | "starting" | "running" | "stopping" | "stopped" | "error";
  failed: boolean;
  server: string | null;
  node_id: string | null;
  bridge: string | null;
  progress: string;
  error: string | null;
  created_at: string;
  ready_at: string | null;
  stopped_at: string | null;
}

export type TemplateState = "here" | "restored" | "missing" | "failed" | "blocked" | "unknown";

export interface TemplateReport {
  servers: string[];
  templates: { name: string; number: number | null; where: Record<string, TemplateState> }[];
  backed_up: string[];
  problems: string[];
  copy_job?: string | null;
}

export interface TemplateCopyJob {
  id: string;
  state: "running" | "done" | "failed" | "busy";
  lines: string[];
  result: TemplateReport | null;
  error: string | null;
}

export const practiceServersApi = {
  getLabTemplates: () => get<TemplateReport>("/api/practice-servers/templates"),
  startTemplateCopy: () => post<Record<string, never>, { job_id: string }>("/api/practice-servers/templates/copy", {}),
  getTemplateCopy: (jobId: string) => get<TemplateCopyJob>(`/api/practice-servers/templates/copy/${jobId}`),
  listRecentPracticeLabs: () => get<PracticeLabRow[]>("/api/practice-servers/labs"),
  readFingerprint: (ip: string, port = 8006) =>
    post<{ ip: string; port: number }, { fingerprint: string; api_url: string }>(
      "/api/practice-servers/fingerprint",
      { ip, port },
    ),
  startPracticeSetup: (body: PracticeSetupBody) =>
    post<PracticeSetupBody, { job_id: string }>("/api/practice-servers", body),
  getPracticeSetup: (jobId: string) => get<SetupJob>(`/api/practice-servers/jobs/${jobId}`),
  getBackupServer: () => get<BackupServerInfo>("/api/practice-servers/backup-server"),
  getBackupServerUsage: () => get<BackupServerUsage>("/api/practice-servers/backup-server/usage"),
  saveBackupServer: (body: BackupServerBody) =>
    put<BackupServerBody, BackupServerInfo>("/api/practice-servers/backup-server", body),
  inspectBackupServer: (body: BackupLoginBody) =>
    post<BackupLoginBody, BackupServerLook>("/api/practice-servers/backup-server/inspect", body),
  connectBackupServer: (body: BackupConnectBody) =>
    post<BackupConnectBody, BackupConnectResult>("/api/practice-servers/backup-server/connect", body),
  removeBackupServer: () => del<BackupServerInfo>("/api/practice-servers/backup-server"),
};
