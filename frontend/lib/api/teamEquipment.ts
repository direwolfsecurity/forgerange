// lib/api/teamEquipment.ts
//
// Range equipment given to teams, rangeplay's teams.csv, a person's own
// teams and password, and the class roster. Types mirror
// app/schemas/team_equipment.py, app/schemas/roster.py and app/schemas/me.py.

import { API_BASE, apiFetch, del, get, post, put } from "./client";

export interface Equipment {
  id: string;
  name: string;
  kind: string;
  zone: string;
  role: string;
  platform: string | null;
  mgmt_address: string | null;
  seat_network: string | null;
  seat: number | null;
  status: string;
  team_id: string | null;
  team_name: string | null;
  // Filled in for a team's own list only (see app/schemas/team_equipment.py).
  is_server?: boolean;
  /** A Proxmox server with one login on: this link signs the student in. */
  open_url?: string | null;
  host?: string | null;
  runs_on?: string | null;
  runs_on_guessed?: boolean;
  services?: DeviceService[];
  added_by?: string;
  marker?: string | null;
  last_check_in?: string | null;
  // Servers: where the service checker reaches it from outside the team firewall.
  outside_address?: string | null;
}

export interface DeviceService {
  id: string;
  service: string;
  address: string;
  port: number;
  proto: string;
}

export interface Live {
  // degraded: some of the service checker's levels pass, not all.
  reach: "up" | "degraded" | "down" | "no_address" | "not_checked";
  how: string | null;
  level?: number | null;
  max_level?: number | null;
  problem?: string | null;
  checked_at?: string | null;
  changed_at?: string | null;
  // It was up and isn't now.
  regressed?: boolean;
}

export interface TeamLive {
  checked_at: string;
  devices: Record<string, Live>;
  services: Record<string, Live>;
  // "checker": services come from the service checker; "forgerange": a plain connect from ForgeRange.
  source?: "checker" | "forgerange";
  checker_error?: string | null;
}

export interface TeamCheckResult {
  checked: number;
  inside_left_to_agent: number;
}

export interface MyTeam {
  team_id: string;
  name: string;
  color: string | null;
  members: string[];
  people?: { username: string; avatar_url: string | null }[];
  equipment: Equipment[];
}

export interface RosterRow {
  line: number;
  alias: string;
  team: string | null;
  role: string;
  result: "new" | "exists" | "error";
  message: string | null;
  setup_code: string | null;
}

export interface RosterResult {
  applied: boolean;
  rows: RosterRow[];
  teams_created: string[];
}

export const teamEquipmentApi = {
  getTeamEquipment: (teamId: string) =>
    get<Equipment[]>(`/api/teams/${teamId}/equipment`),
  setTeamEquipment: (teamId: string, assetIds: string[]) =>
    put<{ asset_ids: string[] }, Equipment[]>(`/api/teams/${teamId}/equipment`, {
      asset_ids: assetIds,
    }),
  setServerHost: (teamId: string, assetId: string, host: string | null) =>
    put<{ host: string | null }, Equipment[]>(
      `/api/teams/${teamId}/equipment/${assetId}/host`,
      { host }
    ),
  getTeamLive: (teamId: string) => get<TeamLive>(`/api/teams/${teamId}/live`),
  // The Check buttons: the service checker checks now (unscored), once a minute per button.
  checkTeamNow: (teamId: string, assetId?: string) =>
    post<{ asset_id?: string }, TeamCheckResult>(
      `/api/teams/${teamId}/check`,
      assetId ? { asset_id: assetId } : {}
    ),
  listAssignableEquipment: () => get<Equipment[]>("/api/range/equipment"),
  // Text: apiFetch hands back non-JSON bodies unparsed.
  downloadTeamsCsv: () => get<string>("/api/range/teams.csv"),

  myTeams: () => get<MyTeam[]>("/api/me/teams"),
  // My picture: any PNG/JPEG/GIF/WebP; the server re-draws it as a 256px PNG.
  uploadMyAvatar: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<{ avatar_url: string }>("/api/me/avatar", { method: "PUT", body: form });
  },
  removeMyAvatar: () => del<null>("/api/me/avatar"),
  // An instructor taking down a player's picture.
  removeUserAvatar: (userId: string) => del<null>(`/api/users/${userId}/avatar`),
  changeMyPassword: (currentPassword: string, newPassword: string) =>
    put<{ current_password: string; new_password: string }, null>("/api/me/password", {
      current_password: currentPassword,
      new_password: newPassword,
    }),

  importRoster: (csv: string, apply: boolean) =>
    post<{ csv: string; apply: boolean }, RosterResult>("/api/users/roster", { csv, apply }),
  newSetupCode: (userId: string) =>
    post<undefined, { username: string; setup_code: string }>(
      `/api/users/${userId}/setup-code`
    ),
};

/** Save text as a file in the browser. */
export function saveTextFile(text: string, fileName: string, type = "text/csv") {
  const blob = new Blob([text], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
}

// A /uploads/... path from the API as a URL the browser can load (the API can
// sit on another origin in development; on the classroom server it is "").
export function uploadUrl(path: string | null | undefined): string | null {
  return path ? `${API_BASE}${path}` : null;
}

// Tell the app shell that /api/me changed (new picture), so the top bar updates.
export function announceMeChanged(): void {
  window.dispatchEvent(new Event("forgerange:me-changed"));
}
