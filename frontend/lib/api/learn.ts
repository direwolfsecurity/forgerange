// lib/api/learn.ts
//
// Learn (/api/learn): the Content library, flash card packs, PCAP
// exercises, attempts, teacher progress. Types mirror app/schemas/learn.py.

import { API_BASE, apiFetch, get, normalizePath, post, put } from "./client";

export type PackLevel = "intro" | "core" | "advanced";

export interface MyStats {
  tries: number;
  best: number | null;
  latest: number | null;
  done: boolean;
  open_attempt_id: string | null;
  open_seen: number;
  open_total: number;
  last_played_at: string | null;
}

export interface PackChange {
  version: string;
  date: string;
  notes: string;
}

/** Who puts a pack out and when. Empty strings / null for packs loaded before this existed. */
export interface PackCredits {
  publisher: string;
  authors: string[];
  license: string;
  released: string | null;
}

export interface LearnPack extends PackCredits {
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
  added_at: string;
  updated_at: string;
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
  changes: PackChange[];
}

export type CardAnswer = "known" | "again";

export interface LearnAttempt {
  id: string;
  pack_id: string;
  pack_version: string;
  // Flash cards: card id -> answer. PCAP exercises use their own view (PcapExercise).
  answers: Record<string, CardAnswer>;
  total: number;
  seen: number;
  known: number;
  score: number;
  done: boolean;
  started_at: string;
  finished_at: string | null;
}

export interface LibraryPack extends PackCredits {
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
  publisher: string | null;
  released: string | null;
  changes: PackChange[];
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
  packs: { id: string; title: string; type: string; items: number }[];
  students: { user_id: string; username: string; avatar_url: string | null; cells: ProgressCell[] }[];
}

// ---------------------------------------------------------------- PCAP exercises

export interface PcapFrame {
  number: number;
  time: number;
  source: string;
  destination: string;
  protocol: string;
  length: number;
  info: string;
}

export interface PcapWhere {
  frame: number | null;
  field: string | null;
  filter: string | null;
  offset: number | null;
  length: number | null;
  hex: string | null;
  row: PcapFrame | null;
}

export interface PcapQuestion {
  id: string;
  ask: string;
  kind: "mac" | "ip" | "number" | "text";
  choices: string[];
  points: number;
  state: "open" | "right" | "wrong";
  tries_left: number;
  has_hint: boolean;
  hint: string | null;
  given: string[];
  earned: number;
  reveal: { answer: string; explain: string; where: PcapWhere } | null;
}

export interface PcapExercise {
  attempt: Omit<LearnAttempt, "answers"> & { answers: Record<string, unknown> };
  pack_title: string;
  intro: string | null;
  file_name: string;
  frame_count: number;
  questions: PcapQuestion[];
  frames: PcapFrame[];
}

// ---------------------------------------------------------------- Packet builder

export type FieldKind = "mac" | "ip" | "number" | "flags" | "choice" | "text";

export interface BuilderFieldDef {
  id: string;
  label: string;
  kind: FieldKind;
  wireshark: string;
  low?: number;
  high?: number;
  choices?: string[];
  optional?: boolean;
}

export interface BuilderLayerDef {
  key: string;
  name: string;
  fields: BuilderFieldDef[];
}

export interface ShownPacket {
  label: string;
  layers: { key: string; name: string; fields: { id: string; label: string; value: string; wireshark: string }[] }[];
}

export interface BuildResult {
  layers: string[];
  values: Record<string, string>;
  marks: Record<string, boolean>;
  stack_ok: boolean;
}

export interface BuilderPuzzle {
  id: string;
  title: string;
  ask: string;
  points: number;
  state: "open" | "right" | "wrong";
  tries_left: number;
  has_hint: boolean;
  hint: string | null;
  earned: number;
  build_layers: boolean;
  given: ShownPacket[];
  /** null while open when the student must pick the layers. */
  reply_layers: string[] | null;
  /** Fields filled in for the student. */
  shown: Record<string, string>;
  tray: string[];
  last: BuildResult | null;
  reveal: { packet: ShownPacket; any: string[]; why: Record<string, string>; explain: string } | null;
}

export interface PacketBuilder {
  attempt: Omit<LearnAttempt, "answers"> & { answers: Record<string, unknown> };
  pack_title: string;
  intro: string | null;
  catalog: { layers: BuilderLayerDef[]; stacks: string[][] };
  puzzles: BuilderPuzzle[];
}

/** Download a try's capture with the session cookie and save it as a file. */
async function downloadCapture(attemptId: string, fileName: string): Promise<void> {
  const res = await fetch(`${API_BASE}${normalizePath(`/api/learn/attempts/${attemptId}/capture.pcap`)}`, {
    credentials: "include",
  });
  if (!res.ok) throw new Error(`Could not download the capture (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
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

  getPcapExercise: (attemptId: string) => get<PcapExercise>(`/api/learn/attempts/${attemptId}/exercise`),
  showPcapHint: (attemptId: string, questionId: string) =>
    post<{ question_id: string }, PcapExercise>(`/api/learn/attempts/${attemptId}/hint`, { question_id: questionId }),
  answerPcapQuestion: (attemptId: string, questionId: string, answer: string) =>
    post<{ question_id: string; answer: string }, { right: boolean; message: string; exercise: PcapExercise }>(
      `/api/learn/attempts/${attemptId}/answer`,
      { question_id: questionId, answer },
    ),
  downloadPcapCapture: downloadCapture,

  getPacketBuilder: (attemptId: string) => get<PacketBuilder>(`/api/learn/attempts/${attemptId}/builder`),
  showBuilderHint: (attemptId: string, puzzleId: string) =>
    post<{ puzzle_id: string }, PacketBuilder>(`/api/learn/attempts/${attemptId}/builder/hint`, { puzzle_id: puzzleId }),
  answerBuilderPuzzle: (attemptId: string, puzzleId: string, layers: string[] | null, values: Record<string, string>) =>
    post<
      { puzzle_id: string; layers: string[] | null; values: Record<string, string> },
      { right: boolean; message: string; builder: PacketBuilder }
    >(`/api/learn/attempts/${attemptId}/builder/answer`, { puzzle_id: puzzleId, layers, values }),

  getLearnProgress: (classId?: string) =>
    get<LearnProgress>(`/api/learn/progress${classId ? `?class_id=${encodeURIComponent(classId)}` : ""}`),
};

export const LEVEL_LABEL: Record<PackLevel, string> = {
  intro: "Intro",
  core: "Core",
  advanced: "Advanced",
};

export const TYPE_LABEL: Record<string, string> = {
  flashcards: "Flash cards",
  pcap: "Packet captures",
  packets: "Packet builder",
};

/** "12 cards" or "8 questions". */
export function itemCount(type: string, n: number): string {
  const word = type === "pcap" ? "question" : type === "packets" ? "puzzle" : "card";
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}
