// lib/api/teams.ts
import { get, post, put, del, apiFetch } from "./client";
import type { Team } from "../types";

// ------------------------------------------------------
// Request Payload Types
// ------------------------------------------------------
export interface CreateTeamPayload {
  name: string;
  org_id: string | null;
  color?: string | null;
}

export interface UpdateTeamPayload {
  name?: string;
  org_id?: string | null;
  color?: string | null;
}

// ------------------------------------------------------
// Teams API
// ------------------------------------------------------
export const teamsApi = {
  // List all teams
  listTeams: () => get<Team[]>("/api/teams"),

  // Get a single team
  getTeam: (id: string) => get<Team>(`/api/teams/${id}`),

  // Create new team
  createTeam: (data: CreateTeamPayload) =>
    post<CreateTeamPayload, Team>("/api/teams", data),

  // Update existing team
  updateTeam: (id: string, data: UpdateTeamPayload) =>
    put<UpdateTeamPayload, Team>(`/api/teams/${id}`, data),

  // Delete team
  deleteTeam: (id: string) => del<void>(`/api/teams/${id}`),

  // Upload a team logo
  uploadTeamLogo: (id: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);

    return apiFetch<Team>(`/api/teams/${id}/logo`, {
      method: "POST",
      body: formData,
    });
  },
};
