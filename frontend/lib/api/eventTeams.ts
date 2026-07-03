// frontend/lib/api/eventTeams.ts

import { get, post, put, del } from "./client";

export type EventTeamStatus = "enrolled" | "withdrawn";

export type EventTeam = {
  id: string;
  event_id: string;
  team_id: string;
  status: EventTeamStatus;
  seed: number | null;
  bracket_position: number | null;
  joined_at: string;
};

export type EventTeamCreatePayload = {
  team_id: string;
  status?: EventTeamStatus;
  seed?: number | null;
  bracket_position?: number | null;
};

export type EventTeamUpdatePayload = {
  status?: EventTeamStatus;
  seed?: number | null;
  bracket_position?: number | null;
};

export const eventTeamsApi = {
  listEventTeams: (eventId: string) =>
    get<EventTeam[]>(`/api/events/${eventId}/teams`),

  enrollTeam: (eventId: string, payload: EventTeamCreatePayload) =>
    post<EventTeamCreatePayload, EventTeam>(
      `/api/events/${eventId}/teams`,
      payload
    ),

  updateEventTeam: (
    eventId: string,
    teamId: string,
    payload: EventTeamUpdatePayload
  ) =>
    put<EventTeamUpdatePayload, EventTeam>(
      `/api/events/${eventId}/teams/${teamId}`,
      payload
    ),

  removeEventTeam: (eventId: string, teamId: string) =>
    del<void>(`/api/events/${eventId}/teams/${teamId}`),
};
