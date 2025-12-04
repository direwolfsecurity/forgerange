// lib/api/team_roles.ts
import { get, post, put, del } from "./client";
import type { TeamRole } from "../types";

interface CreateTeamRole {
  name: string;
  description?: string | null;
}

interface UpdateTeamRole {
  name?: string;
  description?: string | null;
}

export const teamRolesApi = {
  listTeamRoles: () =>
    get<TeamRole[]>("/api/team-roles"),

  getTeamRole: (id: string) =>
    get<TeamRole>(`/api/team-roles/${id}`),

  createTeamRole: (data: CreateTeamRole) =>
    post<CreateTeamRole, TeamRole>("/api/team-roles", data),

  updateTeamRole: (id: string, data: UpdateTeamRole) =>
    put<UpdateTeamRole, TeamRole>(`/api/team-roles/${id}`, data),

  deleteTeamRole: (id: string) =>
    del<void>(`/api/team-roles/${id}`),
};
