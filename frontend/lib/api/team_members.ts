// frontend/lib/api/team_members.ts

import { get, post, put, del } from "./client";
import type { TeamMember } from "../types";

// -------------------------------------------------------------
// Payload types (frontend standard: number | null for role_id)
// -------------------------------------------------------------
export interface CreateTeamMember {
  user_id: string;
  team_role_id?: number | null;
  // Take a player off their old team first.
  move?: boolean;
}

export interface UpdateTeamMember {
  team_role_id?: number | null;
}

// -------------------------------------------------------------
// API CLIENT — Fully normalized
// -------------------------------------------------------------
export const teamMembersApi = {
  // -----------------------------------------------------------
  // LIST MEMBERS
  // Normalizes team_role_id: string|null → number|null
  // -----------------------------------------------------------
  listTeamMembers: async (teamId: string): Promise<TeamMember[]> => {
    const data = await get<TeamMember[]>(`/api/teams/${teamId}/members`);

    return data.map((m) => ({
      ...m,
      team_role_id:
        m.team_role_id !== undefined && m.team_role_id !== null
          ? Number(m.team_role_id)
          : null,
    }));
  },

  // -----------------------------------------------------------
  // ADD MEMBER
  // -----------------------------------------------------------
  addTeamMember: async (teamId: string, data: CreateTeamMember) => {
    return post(`/api/teams/${teamId}/members`, data);
  },

  // -----------------------------------------------------------
  // UPDATE MEMBER ROLE
  // -----------------------------------------------------------
  updateTeamMember: async (
    teamId: string,
    memberId: string,
    data: UpdateTeamMember
  ) => {
    return put(`/api/teams/${teamId}/members/${memberId}`, data);
  },

  // -----------------------------------------------------------
  // REMOVE MEMBER
  // -----------------------------------------------------------
  deleteTeamMember: async (teamId: string, memberId: string) => {
    return del(`/api/teams/${teamId}/members/${memberId}`);
  },
};
