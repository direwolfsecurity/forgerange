// lib/api/practice.ts
//
// Practice (/api/practice): hands-on VM labs. Types mirror app/schemas/practice.py.
// Labs, a lab's instructions at each Dreyfus level, and runs (Play, Extend, Stop, the Kali console).

import { get, post } from "./client";
import type { PackChange, PackCredits, PackLevel } from "./learn";

/** The student's own finished tries of a lab (null: none yet). */
export interface PlayedSummary {
  tries: number;
  last_score: number;
  last_level_name: string;
  last_played_at: string;
  best_score: number;
}

export interface PracticeLab extends PackCredits {
  id: string;
  key: string;
  title: string;
  summary: string;
  version: string;
  level: PackLevel;
  minutes: number;
  frameworks: string[];
  tags: string[];
  tasks: number;
  questions: number;
  total_points: number;
  machines: number;
  added_at: string;
  updated_at: string;
  played: PlayedSummary | null;
}

export interface DreyfusLevel {
  level: number;
  name: string;
  hints: boolean;
}

export interface LabMachine {
  id: string;
  role: "attacker" | "target";
  ip: string;
}

export interface LabQuestion {
  id: string;
  ask: string;
  points: number;
  kind: "text" | "flag";
}

/** Only the parts the chosen level shows: goal, tool, do (the exact command), expect. */
export interface LabTaskText {
  goal?: string;
  tool?: string;
  do?: string;
  expect?: string;
}

export interface LabTask {
  id: string;
  title: string | null;
  text: LabTaskText;
  hint_available: boolean;
  questions: LabQuestion[];
}

export interface PracticeLabDetail extends PracticeLab {
  levels: DreyfusLevel[];
  shown_level: number;
  level_name: string;
  objective: string | null;
  intro: string | null;
  lab_machines: LabMachine[];
  lab_tasks: LabTask[];
  changes: PackChange[];
}

export type RunState = "queued" | "starting" | "running" | "stopping" | "stopped" | "error";

/** A student's run of a lab. Never holds flags, the server or VM numbers. */
export interface PracticeRun {
  id: string;
  lab_id: string | null;
  title: string;
  level: number;
  level_name: string;
  state: RunState;
  progress: string;
  failed: boolean;
  stop_reason: string | null;
  queue_position: number | null;
  created_at: string;
  ready_at: string | null;
  expires_at: string | null;
  stopped_at: string | null;
  seconds_left: number | null;
  extended: boolean;
  can_extend: boolean;
  console: boolean;
  machines: LabMachine[];
  /** Points so far, of total_points. */
  score: number;
  total_points: number;
  /** Question id -> how it went. The text typed is never kept. */
  answers: Record<string, QuestionState>;
  /** Task id -> hint text, for hints already taken. */
  hints: Record<string, string>;
  /** Every question answered right. */
  done: boolean;
}

export interface QuestionState {
  correct: boolean;
  tries: number;
  points: number;
}

export interface AnswerResult extends QuestionState {
  question: string;
  already: boolean;
  score: number;
  total_points: number;
  done: boolean;
}

export const RUN_ACTIVE: RunState[] = ["queued", "starting", "running", "stopping"];

export const practiceApi = {
  listPracticeLabs: () => get<PracticeLab[]>("/api/practice/labs"),
  getPracticeLab: (labId: string, level: number) =>
    get<PracticeLabDetail>(`/api/practice/labs/${labId}?level=${level}`),
  playPracticeLab: (labId: string, level: number) =>
    post<{ level: number }, PracticeRun>(`/api/practice/labs/${labId}/runs`, { level }),
  /** The student's own finished runs of this lab, newest first: their results. */
  getMyPracticeRuns: (labId: string) => get<PracticeRun[]>(`/api/practice/labs/${labId}/my-runs`),
  getCurrentPracticeRun: () => get<PracticeRun | null>("/api/practice/runs/current"),
  getPracticeRun: (runId: string) => get<PracticeRun>(`/api/practice/runs/${runId}`),
  extendPracticeRun: (runId: string) => post<undefined, PracticeRun>(`/api/practice/runs/${runId}/extend`, undefined),
  stopPracticeRun: (runId: string) => post<undefined, PracticeRun>(`/api/practice/runs/${runId}/stop`, undefined),
  /** Check one answer (or flag). Unlimited tries; a right answer counts once. */
  answerPracticeQuestion: (runId: string, question: string, answer: string) =>
    post<{ question: string; answer: string }, AnswerResult>(`/api/practice/runs/${runId}/answers`, { question, answer }),
  /** Show a task's hint. The first time, its unanswered questions drop to half points. */
  takePracticeHint: (runId: string, task: string) =>
    post<{ task: string }, { task: string; hint: string; first: boolean }>(`/api/practice/runs/${runId}/hints`, { task }),
  /** Ask for the Kali console: a one-time socket path and the VNC password it asks for. */
  openPracticeConsole: (runId: string) =>
    post<undefined, PracticeConsoleTicket>(`/api/practice/runs/${runId}/console`, undefined),
};

export type PracticeConsoleTicket = {
  ws_path: string;
  password: string;
};

