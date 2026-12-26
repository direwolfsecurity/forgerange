// lib/api/coreBuilds.ts
//
// Admin -> Proxmox -> "Build the grey core": run the range repo's
// build-core.sh on a Proxmox host with its root password typed once
// (app/routes/core_build.py).

import { get, post } from "./client";

export interface HostKey {
  type: string;
  fingerprint: string;
  check_command: string;
}

export interface CoreBuildBody {
  ip: string;
  username: string;
  password: string;
  fingerprint: string;
  go: boolean;
  standalone: boolean;
  storage?: string;
  skip: string[];
  container_password?: string;
  follow_only: boolean;
}

export interface CoreBuildJob {
  id: string;
  ip: string;
  go: boolean;
  follow_only: boolean;
  standalone: boolean;
  state: "running" | "done" | "failed";
  error: string | null;
  step: string | null;
  steps_done: string[];
  steps: string[];
  checks_failed: number | null;
  test_mode: boolean;
  exit_code: number | null;
  started_at: string;
  finished_at: string | null;
  lines?: string[];
}

// What build-core.sh can leave out (root-a, root-b and resolver can't be). The last three live on
// another box: packages and git on mirror, portal on check.
export const SKIPPABLE_BOXES = ["rdns", "ca", "check", "whois", "geoip", "mqtt", "mirror", "syslog", "control", "checker",
  "packages", "git", "portal"];

export const coreBuildsApi = {
  readHostKey: (ip: string) => post<{ ip: string }, HostKey>("/api/core-builds/host-key", { ip }),
  startCoreBuild: (body: CoreBuildBody) => post<CoreBuildBody, { job_id: string }>("/api/core-builds", body),
  getCoreBuild: (jobId: string) => get<CoreBuildJob>(`/api/core-builds/${jobId}`),
  listCoreBuilds: () => get<CoreBuildJob[]>("/api/core-builds"),
};
