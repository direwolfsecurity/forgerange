// lib/api/teams.ts
import { get, post, put, del, apiFetch } from "./client";
import type { Team } from "../types";

// ------------------------------------------------------
// Request Payload Types
// ------------------------------------------------------

/**
 * Create payload intentionally omits org_id.
 * Backend injects org_id from authenticated user context.
 */
export interface CreateTeamPayload {
  name: string;
  color?: string | null;
}

/**
 * Update payload allows org reassignment
 * (platform admin only, enforced server-side).
 */
export interface UpdateTeamPayload {
  name?: string;
  color?: string | null;
  org_id?: string;
}

// ------------------------------------------------------
// Teams API
// ------------------------------------------------------

export const teamsApi = {
  // List all teams (org-scoped by backend)
  listTeams: () => get<Team[]>("/api/teams"),

  // Get a single team
  getTeam: (id: string) => get<Team>(`/api/teams/${id}`),

  // Create new team (org inferred)
  createTeam: (data: CreateTeamPayload) =>
    post<CreateTeamPayload, Team>("/api/teams", data),

  // Update existing team
  updateTeam: (id: string, data: UpdateTeamPayload) =>
    put<UpdateTeamPayload, Team>(`/api/teams/${id}`, data),

  // Delete team (platform admin only)
  deleteTeam: (id: string) =>
    del<void>(`/api/teams/${id}`),

  // Upload a team logo
  uploadTeamLogo: (id: string, file: File) => {
    const formData = new FormData();
    formData.append("file", file);

    return apiFetch<Team>(`/api/teams/${id}/logo`, {
      method: "POST",
      body: formData,
    });
  },
  // -------------------------
// TEAM MEMBERS
// -------------------------

addTeamMember: (
  teamId: string,
  data: { user_id: string; team_role_id?: number | null }
) =>
  post(`/api/teams/${teamId}/members`, data),

listTeamMembers: (teamId: string) =>
  get(`/api/teams/${teamId}/members`),

removeTeamMember: (teamId: string, memberId: string) =>
  del<void>(`/api/teams/${teamId}/members/${memberId}`),

updateTeamMember: (
  teamId: string,
  memberId: string,
  data: { team_role_id?: number | null }
) =>
  put(`/api/teams/${teamId}/members/${memberId}`, data),

};
