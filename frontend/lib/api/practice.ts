// lib/api/practice.ts
//
// Practice (/api/practice): hands-on VM labs. Types mirror app/schemas/practice.py.
// Labs, a lab's instructions at each Dreyfus level, and runs (Play, Extend, Stop, the Kali console).

import { API_BASE, get, normalizePath, post } from "./client";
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
  /** What you are up against at this level. Empty: only the instructions change. */
  environment: string;
}

export interface LabMachine {
  id: string;
  role: "attacker" | "target";
  /** Null: finding this machine is part of the lab (Expert). */
  ip: string | null;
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
  /** What you are up against at the shown level. Empty: only the instructions change. */
  environment: string;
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
  /** What the run was played against, like "Moved port, firewall" or "Instructions only". */
  environment: string;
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

/** One IDS signature the lab sensor saw during a run, and how often. */
export interface ProfileAlert {
  sid: number | null;
  signature: string;
  category: string;
  severity: number | null;
  count: number;
  /** Seconds after the lab was ready. */
  first_s: number | null;
}

/** What the lab sensor saw during a run (app/services/practice/solve_profile.py).
 *  It describes how the lab was played. It is never part of the score. */
export interface SolveDescriptors {
  duration_s?: number;
  first_packet_s?: number | null;
  /** When Kali first sent anything (its network was up), seconds after the lab was ready. */
  attacker_up_s?: number | null;
  /** First packet to a target, counted from when Kali was up. */
  first_packet_after_up_s?: number | null;
  bytes_on_wire?: number;
  packets?: number;
  flow_count?: number;
  flows_answered?: number;
  /** The other machines of an Expert lab, and how many of them Kali contacted. */
  neighbors?: number;
  neighbors_touched?: number;
  ports_touched?: number;
  ports_sample?: number[];
  protocols?: string[];
  alert_count?: number;
  alert_signatures?: number;
  first_alert_s?: number | null;
  rules_loaded?: number;
  answers_right?: number;
  attempts?: number;
  hints_used?: number;
  first_right_answer_s?: number | null;
  /** False when the server was not copying lab traffic to the sensor (only broadcasts seen). */
  copied?: boolean;
}

export interface SolveProfile {
  state: "waiting" | "done" | "no_sensor" | "error";
  note: string;
  descriptors: SolveDescriptors;
  alerts: ProfileAlert[];
  has_capture: boolean;
  capture_bytes: number | null;
  capture_truncated: boolean;
  computed_at: string | null;
  /** While waiting: about when the report will be ready (ISO time). */
  ready_after?: string | null;
  /** Teachers only: a right answer with no traffic between the attacker and any target. */
  contradiction?: boolean;
}

/** Download a run's capture with the session cookie and save it as a file. */
async function downloadRunCapture(path: string, fileName: string): Promise<void> {
  const res = await fetch(`${API_BASE}${normalizePath(path)}`, { credentials: "include" });
  if (!res.ok) throw new Error(res.status === 404 ? "The capture is gone (they are kept 7 days)." : `Could not download the capture (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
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
  /** What the lab sensor saw during the student's own run (null until it is over). */
  getPracticeRunProfile: (runId: string) => get<SolveProfile | null>(`/api/practice/runs/${runId}/profile`),
  downloadPracticeRunCapture: (runId: string, fileName: string) =>
    downloadRunCapture(`/api/practice/runs/${runId}/capture.pcap`, fileName),
  /** Teachers: the same, with the contradiction flag. */
  getLabRunProfile: (runId: string) => get<SolveProfile | null>(`/api/operations/labs/${runId}/profile`),
  downloadLabRunCapture: (runId: string, fileName: string) =>
    downloadRunCapture(`/api/operations/labs/${runId}/capture.pcap`, fileName),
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

