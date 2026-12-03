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
  check_name: string | null;
  greyctl_name: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

export type RangeAssetInput = Omit<RangeAsset, "id" | "created_at" | "updated_at">;

export interface ImportResult {
  applied: boolean;
  created: string[];
  updated: string[];
  unchanged: string[];
  errors: { line: number; name: string | null; message: string }[];
}

const BASE = "/api/range/assets";

export const rangeAssetsApi = {
  listRangeAssets: () => get<RangeAsset[]>(BASE),
  createRangeAsset: (body: RangeAssetInput) =>
    post<RangeAssetInput, RangeAsset>(BASE, body),
  updateRangeAsset: (id: string, body: Partial<RangeAssetInput>) =>
    put<Partial<RangeAssetInput>, RangeAsset>(`${BASE}/${id}`, body),
  deleteRangeAsset: (id: string) => del<null>(`${BASE}/${id}`),
  importRangeAssets: (csv: string, apply: boolean) =>
    post<{ csv: string; apply: boolean }, ImportResult>(`${BASE}/import`, { csv, apply }),
  // Returned as text: apiFetch hands back non-JSON bodies unparsed.
  exportRangeAssetsCsv: () => get<string>(`${BASE}/export.csv`),
};

// Live status (/api/range/status). Mirrors RangeStatusOut.
export interface AssetLive {
  reach: "up" | "down" | "not_checked" | "no_address";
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
