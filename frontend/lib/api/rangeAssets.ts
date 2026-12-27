// lib/api/rangeAssets.ts
//
// The range asset inventory (/api/range/assets). Types mirror
// app/schemas/range_asset.py. There is no password field, on purpose.

import { get, post, put, del } from "./client";

export const ASSET_KINDS = [
  "switch", "router", "firewall", "hypervisor", "vm", "container",
  "pi", "appliance", "other",
] as const;
export const ASSET_ZONES = [
  "core", "grey", "white", "red", "seat", "targets", "city", "infrastructure",
] as const;
export const ASSET_STATUSES = [
  "planned", "building", "built", "verified", "not_deployed", "retired",
] as const;

export type AssetKind = (typeof ASSET_KINDS)[number];
export type AssetZone = (typeof ASSET_ZONES)[number];
export type AssetStatus = (typeof ASSET_STATUSES)[number];

export interface AssetAddress {
  address: string;
  // Network size (the 30 in /30). Left out = /24. Used by the network map.
  prefix?: number | null;
  vlan?: number | null;
  label?: string | null;
}

export interface RangeAsset {
  id: string;
  name: string;
  kind: AssetKind;
  zone: AssetZone;
  role: string;
  platform: string | null;
  mgmt_address: string | null;
  addresses: AssetAddress[];
  seat_network: string | null;
  host: string | null;
  login_user: string | null;
  ssh_alias: string | null;
  build_guide: string | null;
  status: AssetStatus;
  oxidized_name: string | null;
  // What the backup server and rangeplay need: Oxidized's model (ios, asa)
  // and group (picks the device login there), and the SSH port (blank = 22).
  oxidized_model: string | null;
  oxidized_group: string | null;
  ssh_port: number | null;
  check_name: string | null;
  greyctl_name: string | null;
  notes: string;
  // hand, import, or the ForgeRange build that added it (set by the backend).
  added_by: AddedBy;
  added_ref: string | null;
  created_at: string;
  updated_at: string;
}

export type AddedBy =
  | "hand" | "import" | "core_build" | "proxmox_server" | "practice_setup" | "backup_server"
  | "self_register";

export type RangeAssetInput = Omit<
  RangeAsset, "id" | "created_at" | "updated_at" | "added_by" | "added_ref"
>;

const BASE = "/api/range/assets";

export const rangeAssetsApi = {
  listRangeAssets: () => get<RangeAsset[]>(BASE),
  createRangeAsset: (body: RangeAssetInput) =>
    post<RangeAssetInput, RangeAsset>(BASE, body),
  updateRangeAsset: (id: string, body: Partial<RangeAssetInput>) =>
    put<Partial<RangeAssetInput>, RangeAsset>(`${BASE}/${id}`, body),
  deleteRangeAsset: (id: string) => del<null>(`${BASE}/${id}`),
  // Returned as text: apiFetch hands back non-JSON bodies unparsed.
  exportRangeAssetsCsv: () => get<string>(`${BASE}/export.csv`),
};

// Live status (/api/range/status). Mirrors RangeStatusOut.
export interface AssetLive {
  reach: "up" | "degraded" | "down" | "not_checked" | "no_address";
  how: string | null;
  ms: number | null;
  backup: {
    status: "success" | "no_connection" | "fail" | "never" | "not_in_oxidized" | string;
    last_end: string | null;
    late: boolean;
  } | null;
}

export interface RangeStatus {
  checked_at: string;
  oxidized: {
    configured: boolean;
    error: string | null;
    healthy: boolean | null;
    devices: number | null;
    ok: number | null;
    failing: string[];
    late: string[];
  };
  assets: Record<string, AssetLive>;
}

export const rangeStatusApi = {
  getRangeStatus: (refresh = false) =>
    get<RangeStatus>(`/api/range/status${refresh ? "?refresh=true" : ""}`),
};

// The network map (/api/range/map), worked out by the backend from the
// inventory's addresses (app/services/range_map.py). Live status is not in
// here: the map page reads getRangeStatus beside it.
export interface MapNetworkNode {
  id: string;
  type: "network";
  cidr: string | null;
  name: string;
  vlan: number | null;
  label: string | null;
  mgmt: boolean;
  inside_of: string | null;
  members: number;
  parent: string | null;
  depth: number;
  island: number;
  order: number;
}

export interface MapDeviceNode {
  id: string;
  type: "device";
  name: string;
  kind: AssetKind;
  zone: AssetZone;
  role: string;
  platform: string | null;
  status: AssetStatus;
  host: string | null;
  login_user: string | null;
  mgmt_address: string | null;
  seat_network: string | null;
  team_id: string | null;
  parent: string | null;
  depth: number;
  island: number;
  order: number;
}

export type MapNode = MapNetworkNode | MapDeviceNode;

export interface MapLink {
  device: string;
  network: string;
  kind: "data" | "mgmt";
  address: string | null;
  role: string | null;
  tree: boolean;
}

export interface MapTeam {
  id: string;
  name: string;
  color: string | null;
  members: string[];
  devices: string[];
}

export interface RangeMap {
  root: string | null;
  islands: string[];
  nodes: MapNode[];
  links: MapLink[];
  teams: MapTeam[];
  notes: string[];
}

export const rangeMapApi = {
  getRangeMap: () => get<RangeMap>("/api/range/map"),
};

// ---------------------------------------------------------------------------
// The backup server and rangeplay (/api/range/sync, /api/range/ansible).
// Mirrors app/routes/range_tools.py. ForgeRange talks to the backup server;
// the browser never does.

export interface FeedDevice {
  name: string;
  address: string;
  model: string;
  group: string;
  port: number;
}

export interface SyncState {
  configured: boolean;
  devices: FeedDevice[];
  teams: { team: string; seat: number }[];
  left_out: { name: string; oxidized_name: string; why: string }[];
  last_send: {
    time: string;
    by: string;
    ok: boolean;
    devices?: number;
    teams?: number;
    id?: string | null;
    error: string | null;
  } | null;
  server: {
    configured: boolean;
    error: string | null;
    data: {
      waiting: string[];
      last: {
        ok: boolean;
        applied_at: string;
        by: string;
        error?: string;
        devices_from_forgerange?: number;
        devices_in_oxidized?: number;
        only_in_server_files?: string[];
        router_db_changed?: boolean;
        team_rows?: number;
        note?: string;
      } | null;
    } | null;
  };
}

export interface AnsibleState {
  installed: boolean;
  playbooks: { name: string; about: string }[];
  hosts: { name: string; address: string; model: string; group: string; seat: string | number;
           teams: string[]; has_login: boolean }[];
  groups: { name: string; hosts: string[] }[];
  skipped?: string[];
  updated: string | null;
  note?: string;
}

export type RunAction = "run" | "lines" | "show";

export interface RunRequest {
  action: RunAction;
  limit: string;
  playbook?: string;
  vars?: Record<string, string>;
  lines?: string[];
  parents?: string;
  command?: string;
  go?: boolean;
}

export interface AnsibleRun {
  id: string;
  state: "queued" | "running" | "done" | "failed";
  by?: string;
  action?: RunAction;
  playbook?: string;
  limit?: string;
  go?: boolean;
  command?: string;
  lines?: string[];
  rc?: number | null;
  changed?: string[];
  error?: string;
  queued_at?: string;
  started_at?: string;
  finished_at?: string | null;
  output?: string;
  next_offset?: number;
}

export const rangeToolsApi = {
  getSync: () => get<SyncState>("/api/range/sync"),
  sendNow: () => post<Record<string, never>, NonNullable<SyncState["last_send"]>>("/api/range/sync", {}),
  getAnsible: () => get<AnsibleState>("/api/range/ansible"),
  listRuns: () => get<{ queued: AnsibleRun[]; runs: AnsibleRun[] }>("/api/range/ansible/runs"),
  startRun: (body: RunRequest) => post<RunRequest, { id: string; queued: boolean }>("/api/range/ansible/runs", body),
  getRun: (id: string, offset: number) => get<AnsibleRun>(`/api/range/ansible/runs/${id}?offset=${offset}`),
};
