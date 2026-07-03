// frontend/lib/api/events.ts

import { get, post, put, del } from "./client";

export type EventPhase =
  | "PreReg"
  | "Reg"
  | "Prep"
  | "Active"
  | "Pause"
  | "Reporting"
  | "Archive";

export type Event = {
  id: string;
  name: string;
  description: string | null;
  start_time: string | null;
  end_time: string | null;
  phase: EventPhase | null;
  mitre_technique_id: string | null;
  mitre_tactic_id: string | null;
  is_active: boolean;
  org_id: string | null;
  created_at: string;
};

export type EventCreatePayload = {
  name: string;
  description?: string | null;
  start_time?: string | null;
  end_time?: string | null;
  phase?: string | null;
  is_active?: boolean;
  /** Omit for a platform (cross-org, super_admin-managed) event. */
  org_id?: string | null;
};

export type EventUpdatePayload = Partial<EventCreatePayload>;

export const eventsApi = {
  listEvents: () => get<Event[]>("/api/events"),

  getEvent: (eventId: string) => get<Event>(`/api/events/${eventId}`),

  createEvent: (payload: EventCreatePayload) =>
    post<EventCreatePayload, Event>("/api/events", payload),

  updateEvent: (eventId: string, payload: EventUpdatePayload) =>
    put<EventUpdatePayload, Event>(`/api/events/${eventId}`, payload),

  deleteEvent: (eventId: string) => del<void>(`/api/events/${eventId}`),
};
