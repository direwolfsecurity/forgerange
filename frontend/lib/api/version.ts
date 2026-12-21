// lib/api/version.ts
//
// GET /api/version: which code the backend runs (app/services/version.py).

import { get } from "./client";

export interface ServerVersion {
  version: string;
  commit: string | null;
  short: string | null;
  branch: string | null;
  started_at: string;
  org_mode?: "single" | "multi";
}

export const versionApi = {
  getServerVersion: () => get<ServerVersion>("/api/version"),
};
