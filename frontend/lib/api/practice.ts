// lib/api/practice.ts
//
// Practice (/api/practice): hands-on VM labs. Types mirror app/schemas/practice.py.
// This first step lists labs and shows a lab's instructions at each Dreyfus level.

import { get } from "./client";
import type { PackChange, PackCredits, PackLevel } from "./learn";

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

export const practiceApi = {
  listPracticeLabs: () => get<PracticeLab[]>("/api/practice/labs"),
  getPracticeLab: (labId: string, level: number) =>
    get<PracticeLabDetail>(`/api/practice/labs/${labId}?level=${level}`),
};
