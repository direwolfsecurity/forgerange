// lib/api/learn.ts
//
// Learn (/api/learn): the Content library, flash card packs, attempts,
// teacher progress. Types mirror app/schemas/learn.py.

import { apiFetch, get, post, put } from "./client";

export type PackLevel = "intro" | "core" | "advanced";

export interface MyStats {
  tries: number;
  best: number | null;
  latest: number | null;
  done: boolean;
  open_attempt_id: string | null;
}

export interface LearnPack {
  id: string;
  key: string;
  type: string;
  title: string;
  summary: string;
  version: string;
  level: PackLevel;
  minutes: number;
  items: number;
  frameworks: string[];
  tags: string[];
  mine: MyStats;
}

export interface FlashCard {
  id: string;
  front: string;
  back: string;
  hint?: string | null;
  image?: string | null;
  image_alt?: string | null;
  frameworks: string[];
}

export interface LearnPackDetail extends LearnPack {
  cards: FlashCard[];
}

export type CardAnswer = "known" | "again";

export interface LearnAttempt {
  id: string;
  pack_id: string;
  pack_version: string;
  answers: Record<string, CardAnswer>;
  total: number;
  seen: number;
  known: number;
  score: number;
  done: boolean;
  started_at: string;
  finished_at: string | null;
}

export interface LibraryPack {
  id: string;
  key: string;
  type: string;
  title: string;
  summary: string;
  version: string;
  level: PackLevel;
  minutes: number;
  items: number;
  frameworks: string[];
  tags: string[];
  active: boolean;
  source: "github" | "upload";
  source_ref: string;
  loaded_at: string;
  loaded_by: string | null;
  students: number;
  attempts: number;
}

export interface LearnRelease {
  ref: string;
  label: string;
  kind: "release" | "branch";
}

export interface PreviewPack {
  key: string;
  title: string;
  type: string | null;
  version: string | null;
  loaded_version: string | null;
  loaded_active: boolean | null;
  items: number;
  status: "new" | "update" | "same" | "older" | "invalid";
  errors: string[];
  unknown_refs: string[];
}

export interface LibraryPreview {
  token: string;
  source: "github" | "upload";
  source_ref: string;
  packs: PreviewPack[];
}

export interface ProgressCell {
  pack_id: string;
  tries: number; // finished tries
  started: boolean;
  best: number | null;
  latest: number | null;
  done: boolean;
  last_at: string | null;
}

export interface LearnProgress {
  packs: { id: string; title: string; items: number }[];
  students: { user_id: string; username: string; avatar_url: string | null; cells: ProgressCell[] }[];
}

export const learnApi = {
  getLearnLibrary: () => get<{ repo: string; can_manage: boolean; packs: LibraryPack[] }>("/api/learn/library"),
  listLearnReleases: () => get<LearnRelease[]>("/api/learn/library/releases"),
  checkLearnRelease: (ref: string) => post<{ ref: string }, LibraryPreview>("/api/learn/library/check", { ref }),
  uploadLearnZip: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<LibraryPreview>("/api/learn/library/upload", { method: "POST", body: form });
  },
  loadLearnPacks: (preview: LibraryPreview, keys: string[]) =>
    post<{ token: string; source: string; source_ref: string; keys: string[] }, LibraryPack[]>(
      "/api/learn/library/load",
      { token: preview.token, source: preview.source, source_ref: preview.source_ref, keys },
    ),
  setLearnPackActive: (packId: string, active: boolean) =>
    put<{ active: boolean }, LibraryPack>(`/api/learn/library/${packId}`, { active }),

  listLearnPacks: () => get<LearnPack[]>("/api/learn/packs"),
  getLearnPack: (packId: string) => get<LearnPackDetail>(`/api/learn/packs/${packId}`),
  startLearnAttempt: (packId: string) =>
    post<Record<string, never>, LearnAttempt>(`/api/learn/packs/${packId}/attempts`, {}),
  getLearnAttempt: (attemptId: string) => get<LearnAttempt>(`/api/learn/attempts/${attemptId}`),
  saveLearnAnswers: (attemptId: string, answers: Record<string, CardAnswer>) =>
    put<{ answers: Record<string, CardAnswer> }, LearnAttempt>(`/api/learn/attempts/${attemptId}`, { answers }),

  getLearnProgress: (classId?: string) =>
    get<LearnProgress>(`/api/learn/progress${classId ? `?class_id=${encodeURIComponent(classId)}` : ""}`),
};

export const LEVEL_LABEL: Record<PackLevel, string> = {
  intro: "Intro",
  core: "Core",
  advanced: "Advanced",
};
