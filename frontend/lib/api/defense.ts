// lib/api/defense.ts
//
// Defense events (CCDC-style scoring). Types mirror app/schemas/defense.py.

import { del, get, post, put } from "./client";

export type DefenseState = "setup" | "running" | "paused" | "ended";

export interface Defense {
  event_id: string;
  event_name: string;
  checker: boolean;
  state: DefenseState;
  path_id: string | null;
  round_minutes: number;
  weights: Record<string, number>;
  board_visible: boolean;
  public_key: string | null;
  started_at: string | null;
  ended_at: string | null;
  rounds_scored: number;
  teams: { team_id: string; name: string }[];
  can_manage: boolean;
  greyctl: boolean;
  grey_snapshot: string | null;
  start_report: string[];
  score_by_name: boolean;
  team_domains: Record<string, string>;
  hostnames: Record<string, string>;
  red_points: number;
  ir_points: number;
  frozen_at: string | null;   // Freeze at End: when the final copy was made
  // How captures score, and the limits that protect blue teams
  tier_percents: number[];
  tier_after_percent: number;
  capture_by: "team" | "player";
  repeat_pays: boolean;
  who_submits: "red" | "any";
  red_cap_percent: number | null;   // null = no limit
  floor_at_zero: boolean;
}

export interface DefenseAdjustment {
  id: string;
  team_id: string;
  team_name: string;
  kind: string;
  points: number;
  reason: string;
  created_at: string;
}

export interface DryRun {
  round: number;
  cells: { team: string; service: string; address: string | null; level: number; max_level: number; problem: string }[];
  left_out: string[];
}

export interface BoardService {
  service: string;
  check_name: string;
  state: "up" | "partly" | "down";
  level: number;
  max_level: number;
  uptime: number;
  points: number;
  problem: string | null;
}

export interface BoardTeam {
  rank: number;
  team_id: string | null;
  name: string;
  side: "blue" | "red";
  score: number;
  service_points: number;
  adjustments: number;
  injects: number;
  incidents: number;
  questions: number;
  red: number;
  red_earned: number;
  red_spared: number;
  possible: number;
  percent: number;
  services: BoardService[];
}

export interface Board {
  event_id: string | null;
  event_name: string;
  state: DefenseState;
  rounds: number;
  round_minutes: number;
  visible: boolean;
  checker_error: string | null;
  updated_at: string;
  teams: BoardTeam[];
}

export interface TeamScore {
  event_id: string;
  event_name: string;
  state: DefenseState;
  board_visible: boolean;
  team: BoardTeam;
  history: {
    service: string;
    check_name: string;
    weight: number;
    rounds: { round: number; at: string; level: number; max_level: number; points: number; problem: string }[];
  }[];
  adjustments: DefenseAdjustment[];
}

export interface LiveEvent {
  event_id: string;
  event_name: string;
  state: "running" | "paused";
  team_id: string | null;
  team_name: string | null;
  side: string | null;
  round: number;
  round_minutes: number;
  started_at: string | null;
  last_round_at: string | null;
  next_round_at: string | null;
}

export interface MyDefense {
  event_id: string;
  event_name: string;
  state: DefenseState;
  team_id: string;
  team_name: string;
  score: number;
  percent: number;
  rank: number | null;
  teams_in_event: number;
}

export interface RedRow {
  time: string;
  team: string;
  operation: string;
  target_host: string;
  target_paw: string;
  tactic: string;
  technique_id: string;
  technique_name: string;
  ability: string;
  command: string;
  status: string;
  result: string;
}

export interface RedImport {
  added: number;
  already: number;
  not_a_hit: number;
  outside_event: number;
  no_team: string[];
}

export interface RedFinding {
  id: string;
  team_id: string | null;
  team_name: string;
  happened_at: string;
  tactic: string;
  technique_id: string;
  technique_name: string;
  target: string;
  ability: string;
  operation: string;
  source: "caldera" | "white" | "beacon" | "claim";
  status: "counted" | "dismissed" | "pending";
  points: number;
  note: string;
  red_team_id: string | null;
  red_team_name: string;
}

export interface TeamSide {
  team_id: string;
  name: string;
  side: "blue" | "red";
}

export interface RedAgent {
  id: string;
  red_team_id: string;
  team_name: string;
  handle: string;
  token: string;
  user_id: string | null;
  user_name: string;
  boxes: number;
  owned: number;
}

export interface BeaconBox {
  box_host: string;
  box_address: string;
  privilege: "root" | "user";
  blue_team_name: string;
  first_seen: string;
  last_seen: string;
  pings: number;
}

export interface MyRed {
  beacon_url: string;
  agents: RedAgent[];
  boxes: BeaconBox[];
}

export interface InjectAnswer {
  id: string;
  team_id: string;
  team_name: string;
  answer: string;
  submitted_at: string;
  late: boolean;
  score: number | null;
  feedback: string;
}

export interface Inject {
  id: string;
  title: string;
  body: string;
  points: number;
  released_at: string | null;
  due_at: string | null;
  due_minutes: number | null;
  answers: InjectAnswer[];
}

export interface Incident {
  id: string;
  team_id: string;
  team_name: string;
  title: string;
  detected_at: string | null;
  target: string;
  technique_id: string;
  summary: string;
  actions: string;
  submitted_at: string;
  score: number | null;
  max_points: number;
  feedback: string;
  finding_id: string | null;
  alert_id?: string | null;   // white cell only: the range sensor alert it matches
}

export interface DefenseSettings {
  path_id?: string;
  round_minutes?: number;
  weights?: Record<string, number>;
  score_by_name?: boolean;
  team_domains?: Record<string, string>;
  hostnames?: Record<string, string>;
  red_points?: number;
  ir_points?: number;
  tier_percents?: number[];
  tier_after_percent?: number;
  capture_by?: "team" | "player";
  repeat_pays?: boolean;
  who_submits?: "red" | "any";
  red_cap_percent?: number | null;
  floor_at_zero?: boolean;
}

export type SubmitOutcome = "captured" | "logged" | "again" | "expired" | "own" | "wrong";

/** The white cell's view of a flag or question. */
export interface Objective {
  id: string;
  /** blue: a question for every blue team about its own network. */
  kind: "flag" | "fixed" | "blue";
  question: string;
  team_id: string | null;
  team_name: string;
  box: string;
  points: number;
  answers: string[];
  /** Blue questions: answers of the teams that have their own, by team id. */
  team_answers: Record<string, string[]>;
  /** Blue questions: teams with no right answer yet; they don't see it. */
  unanswerable: string[];
  out_of_tries: string[];
  shown: boolean;
  flag: string | null;
  flag_made_at: string | null;
  captured_by: string[];
  /** Where it goes on the box; null = by hand. */
  path: string | null;
  server_name: string;
  vmid: number | null;
  /** What the helper found last. new: nothing yet. silent: the helper itself stopped calling. */
  box_state: "by_hand" | "new" | "ok" | "off" | "gone" | "no_agent" | "failed" | "silent";
  box_detail: string;
  box_checked_at: string | null;
  next_flag_waiting: boolean;
  /** "box": it fetched the flag itself. null = not there yet, or by hand. */
  box_via: "helper" | "box" | null;
  /** Why the helper didn't write it, when box_via is "box". */
  helper_state: "" | "off" | "gone" | "no_agent" | "failed" | "silent";
  box_key: "unregistered" | "none" | "open" | "yes" | null;
}

/** A Proxmox server flags can go to, with its boxes as its helper last saw them.
 *  helper "box": a registered box that fetches its own flags; it has no vmid. */
export interface FlagServer {
  asset_id: string;
  name: string;
  team_id: string | null;
  helper: "none" | "silent" | "old" | "ok" | "box";
  boxes: { vmid: number | null; name: string; kind: string; running: boolean; hidden: boolean }[];
}

/** A flag someone deleted or changed on its box. It was put back. */
export interface FlagAlert {
  id: string;
  kind: "deleted" | "changed" | "old" | "rights";
  team_name: string;
  box: string;
  question: string;
  first_at: string;
  last_at: string;
  times: number;
}

export interface ObjectiveBody {
  /** Flags only: the box it goes to. A registered box has no vmid. */
  asset_id?: string;
  vmid?: number;
  place?: "user" | "root";
  kind: "flag" | "fixed" | "blue";
  team_answers?: Record<string, string[]>;
  question: string;
  team_id: string | null;
  box: string;
  points: number;
  answers: string[];
  shown: boolean;
}

export interface Submission {
  id: string;
  at: string;
  team_name: string;
  username: string;
  address: string;
  typed: string;
  outcome: SubmitOutcome;
  question: string;
  box: string;
  owner_name: string;
  old_flag: boolean;
  place: number | null;
  points: number;
}

export interface SharingClue {
  question: string;
  box: string;
  owner_name: string;
  first_team: string;
  first_user: string;
  first_at: string;
  later_team: string;
  later_user: string;
  later_at: string;
  old_flag: boolean;
  same_address: boolean;
}

export interface Sharing {
  close_minutes: number;
  pairs: { teams: string[]; clues: SharingClue[] }[];
  stale: { question: string; box: string; owner_name: string; team: string; username: string; at: string }[];
}

/** A blue question whose right answers the inventory knows. */
export interface SuggestedQuestion {
  question: string;
  team_answers: Record<string, string[]>;
}

export interface BlueQuestion {
  id: string;
  question: string;
  points: number;
  /** null = not answered yet. */
  earned: number | null;
  answered_by: string;
  tries_left: number;
}

export interface MyObjectives {
  /** Blue teams only. */
  questions: BlueQuestion[];
  questions_open: boolean;
  can_submit: boolean;
  tier_percents: number[];
  tier_after_percent: number;
  capture_by: "team" | "player";
  objectives: {
    id: string;
    kind: "flag" | "fixed";
    question: string;
    team_name: string;
    box: string;
    points: number;
    captured: boolean;
    earned: number;
  }[];
}

export interface SubmitResult {
  outcome: SubmitOutcome;
  message: string;
  points: number;
  place: number | null;
  tries_left: number | null;
}

const base = (eventId: string) => `/api/events/${eventId}/defense`;

// Event history (Class > Progress): final results frozen at End.
export interface HistoryEvent {
  event_id: string;
  name: string;
  ended_at: string | null;
  teams_in_event: number;
}

export interface HistoryCell {
  team_name: string;
  side: "blue" | "red";
  rank: number;
  teams_in_event: number;
  total: number;
  percent: number;
  red_earned: number;
}

export interface HistoryRow {
  id: string;
  name: string;
  cells: Record<string, HistoryCell>;
}

export interface EventHistory {
  events: HistoryEvent[];
  teams: HistoryRow[];
  players: HistoryRow[];
}

export interface HistoryFilter {
  classId?: string;
  since?: string;   // YYYY-MM-DD
  until?: string;   // YYYY-MM-DD
}

function historyQuery(f: HistoryFilter): string {
  const q = new URLSearchParams();
  if (f.classId) q.set("class_id", f.classId);
  if (f.since) q.set("since", `${f.since}T00:00:00`);
  if (f.until) q.set("until", `${f.until}T23:59:59`);
  const s = q.toString();
  return s ? `?${s}` : "";
}

export const defenseApi = {
  getEventHistory: (f: HistoryFilter = {}) => get<EventHistory>(`/api/defense/history${historyQuery(f)}`),
  getEventHistoryCsv: (f: HistoryFilter = {}) => get<string>(`/api/defense/history.csv${historyQuery(f)}`),
  refreezeDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/freeze`, {}),
  getDefense: (eventId: string) => get<Defense>(base(eventId)),
  setDefense: (eventId: string, body: DefenseSettings) => put<DefenseSettings, Defense>(base(eventId), body),
  dryRun: (eventId: string) => post<Record<string, never>, DryRun>(`${base(eventId)}/dry-run`, {}),
  startDefense: (eventId: string, body: { grey_snapshot: boolean; team_snapshots: boolean }) =>
    post<typeof body, Defense>(`${base(eventId)}/start`, body),
  pauseDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/pause`, {}),
  resumeDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/resume`, {}),
  endDefense: (eventId: string) => post<Record<string, never>, Defense>(`${base(eventId)}/end`, {}),
  setBoardVisible: (eventId: string, visible: boolean) =>
    put<{ visible: boolean }, Defense>(`${base(eventId)}/board`, { visible }),
  setPublicLink: (eventId: string, on: boolean) =>
    post<{ on: boolean }, Defense>(`${base(eventId)}/public-link`, { on }),
  listAdjustments: (eventId: string) => get<DefenseAdjustment[]>(`${base(eventId)}/adjustments`),
  addAdjustment: (eventId: string, body: { team_id: string; points: number; reason: string }) =>
    post<typeof body, DefenseAdjustment>(`${base(eventId)}/adjustments`, body),
  deleteAdjustment: (eventId: string, id: string) => del<{ deleted: boolean }>(`${base(eventId)}/adjustments/${id}`),
  getBoard: (eventId: string) => get<Board>(`${base(eventId)}/board`),
  getTeamScore: (eventId: string, teamId: string) => get<TeamScore>(`${base(eventId)}/teams/${teamId}`),
  getMyDefense: () => get<MyDefense[]>("/api/me/defense"),
  // Running or paused events my teams are in (competition mode, per player).
  getMyLiveEvents: () => get<LiveEvent[]>("/api/me/live-events"),
  // Running or paused events this person can manage (the white cell's strip).
  getLiveEventsIRun: () => get<LiveEvent[]>("/api/defense/live"),
  getPublicBoard: (key: string) => get<Board>(`/api/public/scoreboard/${encodeURIComponent(key)}`),

  listRed: (eventId: string) => get<RedFinding[]>(`${base(eventId)}/red`),
  importRed: (eventId: string, rows: RedRow[]) =>
    post<{ rows: RedRow[] }, RedImport>(`${base(eventId)}/red/import`, { rows }),
  addRed: (eventId: string, body: { team_id: string; note: string; technique_id?: string; target?: string; points?: number }) =>
    post<typeof body, RedFinding>(`${base(eventId)}/red`, body),
  updateRed: (eventId: string, id: string, body: { status?: "counted" | "dismissed"; points?: number; note?: string }) =>
    put<typeof body, RedFinding>(`${base(eventId)}/red/${id}`, body),

  listSides: (eventId: string) => get<TeamSide[]>(`${base(eventId)}/sides`),
  setSide: (eventId: string, teamId: string, side: "blue" | "red") =>
    put<{ side: "blue" | "red" }, TeamSide>(`${base(eventId)}/sides/${teamId}`, { side }),
  listRedAgents: (eventId: string) => get<RedAgent[]>(`${base(eventId)}/red-agents`),
  addRedAgent: (eventId: string, body: { red_team_id: string; handle: string; user_id?: string }) =>
    post<typeof body, RedAgent>(`${base(eventId)}/red-agents`, body),
  deleteRedAgent: (eventId: string, id: string) => del<{ ok: boolean }>(`${base(eventId)}/red-agents/${id}`),
  getMyRed: (eventId: string) => get<MyRed>(`${base(eventId)}/my-red`),
  submitRedClaim: (eventId: string, body: { agent_id: string; blue_team_id: string; target?: string; note: string }) =>
    post<typeof body, RedFinding>(`${base(eventId)}/claims`, body),

  listObjectives: (eventId: string) => get<Objective[]>(`${base(eventId)}/objectives`),
  addObjective: (eventId: string, body: ObjectiveBody) =>
    post<ObjectiveBody, Objective>(`${base(eventId)}/objectives`, body),
  updateObjective: (eventId: string, id: string, body: Partial<Omit<ObjectiveBody, "kind" | "team_id" | "asset_id" | "vmid" | "place">>) =>
    put<typeof body, Objective>(`${base(eventId)}/objectives/${id}`, body),
  listSuggestedQuestions: (eventId: string) =>
    get<SuggestedQuestion[]>(`${base(eventId)}/suggested-questions`),
  deleteObjective: (eventId: string, id: string) => del<{ deleted: boolean }>(`${base(eventId)}/objectives/${id}`),
  listFlagServers: (eventId: string) => get<FlagServer[]>(`${base(eventId)}/flag-servers`),
  listFlagAlerts: (eventId: string) => get<FlagAlert[]>(`${base(eventId)}/flag-alerts`),
  newObjectiveFlag: (eventId: string, id: string) =>
    post<Record<string, never>, Objective>(`${base(eventId)}/objectives/${id}/new-flag`, {}),
  resetBoxKey: (eventId: string, id: string) =>
    post<Record<string, never>, Objective>(`${base(eventId)}/objectives/${id}/box-key/reset`, {}),
  getSharing: (eventId: string) => get<Sharing>(`${base(eventId)}/sharing`),
  listSubmissions: (eventId: string) => get<Submission[]>(`${base(eventId)}/submissions`),
  getMyObjectives: (eventId: string, teamId: string) =>
    get<MyObjectives>(`${base(eventId)}/my-objectives/${teamId}`),
  submitObjective: (eventId: string, body: { team_id: string; answer: string; objective_id?: string }) =>
    post<typeof body, SubmitResult>(`${base(eventId)}/submit`, body),

  listInjects: (eventId: string) => get<Inject[]>(`${base(eventId)}/injects`),
  addInject: (eventId: string, body: { title: string; body: string; points: number; due_minutes?: number }) =>
    post<typeof body, Inject>(`${base(eventId)}/injects`, body),
  releaseInject: (eventId: string, id: string) =>
    post<Record<string, never>, Inject>(`${base(eventId)}/injects/${id}/release`, {}),
  deleteInject: (eventId: string, id: string) => del<{ deleted: boolean }>(`${base(eventId)}/injects/${id}`),
  answerInject: (eventId: string, id: string, teamId: string, answer: string) =>
    put<{ team_id: string; answer: string }, Inject>(`${base(eventId)}/injects/${id}/answer`, { team_id: teamId, answer }),
  scoreAnswer: (eventId: string, injectId: string, answerId: string, score: number | null, feedback: string) =>
    put<{ score: number | null; feedback: string }, InjectAnswer>(
      `${base(eventId)}/injects/${injectId}/answers/${answerId}`, { score, feedback }),

  listIncidents: (eventId: string) => get<Incident[]>(`${base(eventId)}/incidents`),
  addIncident: (eventId: string, body: {
    team_id: string; title: string; summary: string; actions: string; target: string; technique_id: string;
    detected_at?: string;
  }) => post<typeof body, Incident>(`${base(eventId)}/incidents`, body),
  scoreIncident: (eventId: string, id: string, body: { score: number | null; feedback: string; finding_id: string | null }) =>
    put<typeof body, Incident>(`${base(eventId)}/incidents/${id}`, body),
};
