// lib/api/teamEquipment.ts
//
// Range equipment given to teams, rangeplay's teams.csv, a person's own
// teams and password, and the class roster. Types mirror
// app/schemas/team_equipment.py, app/schemas/roster.py and app/schemas/me.py.

import { get, post, put } from "./client";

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
}

export interface MyTeam {
  team_id: string;
  name: string;
  color: string | null;
  members: string[];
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
  listAssignableEquipment: () => get<Equipment[]>("/api/range/equipment"),
  // Text: apiFetch hands back non-JSON bodies unparsed.
  downloadTeamsCsv: () => get<string>("/api/range/teams.csv"),

  myTeams: () => get<MyTeam[]>("/api/me/teams"),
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
