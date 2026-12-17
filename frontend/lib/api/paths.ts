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

export interface PathTask {
  id: string; // S1, N2, B1...
  title: string;
  done: boolean;
  done_at: string | null;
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
  tasks: PathTask[];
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
  current_step: string | null;
  seat: number | null;
  teacher: boolean;
  doc_files: Record<string, string>;
}

export interface PathDoc {
  id: string;
  title: string;
  markdown: string;
  seat?: number | null;
  team_name?: string | null;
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
  seat: number | null;
  suggested_seat: number | null;
  seat_options: number[];
  current_step: string | null;
  tasks_done: number;
  tasks_total: number;
}

export interface PathService {
  id: string;
  title: string;
  address_template: string;
  address: string | null;
  ports: string[];
  source: "grey" | "inside";
  ping: boolean;
  step_id: string;
  changed_in: string;
  since: string;
}

export interface PathServices {
  path_key: string;
  version: string;
  teams: {
    team_id: string;
    name: string;
    class_id: string | null;
    seat: number | null;
    services: PathService[];
  }[];
}

export interface PathTeams {
  steps: PathGuide[];
  teams: PathTeamRow[];
}

// Tier progress for the teacher's chart (grading evidence, never a grade).
export interface ProgressCell {
  step_id: string;
  signed_at: string | null;
  ticks_done: number;
  ticks_total: number;
  first_tick_at: string | null;
  last_tick_at: string | null;
}

export interface ProgressTeam {
  team_id: string;
  name: string;
  class_id: string | null;
  current_step: string | null;
  passed: number;
  cells: ProgressCell[];
  last_activity_at: string | null;
  services: { up: number; total: number; regressed: number; checked_at: string | null } | null;
}

export interface PathProgress {
  steps: PathGuide[];
  teams: ProgressTeam[];
  checker: "off" | "ok" | "error";
  checker_error: string | null;
}

export interface PathLoadResult {
  source_ref: string;
  loaded: PathSummary[];
  problems: { key: string; errors: string[] }[];
}

export const pathsApi = {
  listPaths: () => get<PathSummary[]>("/api/paths"),
  getPath: (pathId: string) => get<PathDetail>(`/api/paths/${pathId}`),
  getPathDoc: (pathId: string, docId: string, teamId?: string) =>
    get<PathDoc>(
      `/api/paths/${pathId}/docs/${encodeURIComponent(docId)}` +
        (teamId ? `?team_id=${encodeURIComponent(teamId)}` : ""),
    ),
  tickPathTask: (
    pathId: string,
    body: { team_id: string; step_id: string; task_id: string; done: boolean },
  ) => put<typeof body, PathTask>(`/api/paths/${pathId}/tasks`, body),
  setPathTeamState: (
    pathId: string,
    body: {
      team_id: string;
      seat?: number | null;
      current_step?: string | null;
    },
  ) => put<typeof body, PathTeamRow>(`/api/paths/${pathId}/team-state`, body),
  setEveryPathTeam: (pathId: string, currentStep: string) =>
    put<{ current_step: string }, PathTeams>(
      `/api/paths/${pathId}/team-state/all`,
      { current_step: currentStep },
    ),
  getPathServices: (pathId: string) =>
    get<PathServices>(`/api/paths/${pathId}/services`),
  getPathProgress: (pathId: string) =>
    get<PathProgress>(`/api/paths/${pathId}/progress`),
  getPathProgressCsv: (pathId: string) =>
    get<string>(`/api/paths/${pathId}/progress.csv`),
  getPathTeams: (pathId: string) =>
    get<PathTeams>(`/api/paths/${pathId}/teams`),
  setPathSignoff: (
    pathId: string,
    body: { step_id: string; team_id: string; passed: boolean; note?: string },
  ) => put<typeof body, PathTeamRow>(`/api/paths/${pathId}/signoffs`, body),
  setPathActive: (pathId: string, active: boolean) =>
    put<{ active: boolean }, PathSummary>(`/api/paths/${pathId}/active`, {
      active,
    }),
  loadPaths: (ref: string, repo?: string) =>
    post<{ ref: string; repo?: string }, PathLoadResult>(
      "/api/paths/library/load",
      repo ? { ref, repo } : { ref },
    ),
  uploadPathsZip: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<PathLoadResult>("/api/paths/library/upload", {
      method: "POST",
      body: form,
    });
  },
};
