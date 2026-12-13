// lib/api/paths.ts
//
// Paths (/api/paths): ordered steps with a story (for example the company
// ladder), each pointing at Learn packs and Practice labs, plus teacher
// sign-offs per team. Types mirror app/schemas/paths.py.

import { apiFetch, get, post, put } from "./client";

export interface PathRef {
  key: string;
  title: string;
  type: string | null;
  id: string | null; // null: not loaded on this server
  done: boolean;
  tried: boolean;
}

export interface PathStep {
  id: string;
  title: string;
  phase: string;
  learn: PathRef[];
  labs: PathRef[];
  passed: boolean;
  passed_at: string | null;
  note: string;
}

export interface PathGuide {
  id: string;
  title: string;
  audience: "everyone" | "teachers";
}

export interface PathSummary {
  id: string;
  key: string;
  title: string;
  summary: string;
  version: string;
  unit: "team" | "student";
  steps: number;
  passed: number;
  active: boolean;
  publisher: string;
  authors: string[];
  license: string;
  released: string | null;
  source_ref: string;
  loaded_at: string | null;
}

export interface PathDetail extends PathSummary {
  intro: string;
  step_list: PathStep[];
  guides: PathGuide[];
  team_id: string | null;
  team_name: string | null;
  next_step: string | null;
  teacher: boolean;
  doc_files: Record<string, string>;
}

export interface PathDoc {
  id: string;
  title: string;
  markdown: string;
}

export interface SignoffCell {
  step_id: string;
  signed_at: string;
  note: string;
}

export interface PathTeamRow {
  team_id: string;
  name: string;
  class_id: string | null;
  passed: SignoffCell[];
}

export interface PathTeams {
  steps: PathGuide[];
  teams: PathTeamRow[];
}

export interface PathLoadResult {
  source_ref: string;
  loaded: PathSummary[];
  problems: { key: string; errors: string[] }[];
}

export const pathsApi = {
  listPaths: () => get<PathSummary[]>("/api/paths"),
  getPath: (pathId: string) => get<PathDetail>(`/api/paths/${pathId}`),
  getPathDoc: (pathId: string, docId: string) =>
    get<PathDoc>(`/api/paths/${pathId}/docs/${encodeURIComponent(docId)}`),
  getPathTeams: (pathId: string) => get<PathTeams>(`/api/paths/${pathId}/teams`),
  setPathSignoff: (pathId: string, body: { step_id: string; team_id: string; passed: boolean; note?: string }) =>
    put<typeof body, PathTeamRow>(`/api/paths/${pathId}/signoffs`, body),
  setPathActive: (pathId: string, active: boolean) =>
    put<{ active: boolean }, PathSummary>(`/api/paths/${pathId}/active`, { active }),
  loadPaths: (ref: string, repo?: string) =>
    post<{ ref: string; repo?: string }, PathLoadResult>("/api/paths/library/load", repo ? { ref, repo } : { ref }),
  uploadPathsZip: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<PathLoadResult>("/api/paths/library/upload", { method: "POST", body: form });
  },
};
