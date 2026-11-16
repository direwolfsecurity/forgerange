// frontend/lib/api/read/sessionCompletion.ts

import { get } from "../client";

export type SessionEvent = {
  event_type: string;
  actor_type?: string | null;
  occurred_at: string;
  metadata_json?: Record<string, unknown> | null;
};

export type TimelineMarkerType =
  | "started"
  | "first_traffic"
  | "first_relevant_traffic"
  | "last_activity"
  | "marked_done";

export type TimelineMarker = {
  marker: TimelineMarkerType;
  at?: string | null;
  actor_type?: string | null;
};

export type IntentAnchor = {
  anchor_id: string;
  anchor_key: string;
  anchor_name: string;
  anchor_description?: string | null;
  awarded: boolean;
  awarded_at?: string | null;
};

export type NetworkFlow = {
  timestamp: string;
  source_ip?: string | null;
  destination_ip?: string | null;
  destination_port?: number | null;
  protocol?: string | null;
  duration_s?: number | null;
  bytes_orig?: number | null;
  bytes_resp?: number | null;
};

export type SessionCompletion = {
  session_id: string;
  experience_id: string;
  participant_id: string;
  state: string;
  started_at?: string | null;
  ended_at?: string | null;

  events: SessionEvent[];
  timeline: TimelineMarker[];

  intent: IntentAnchor[];

  response_text?: string | null;
  response_captured_at?: string | null;

  network: NetworkFlow[];
};

export const readSessionCompletionApi = {
  getSessionCompletion: (sessionId: string) =>
    get<SessionCompletion>(`/api/read/sessions/${sessionId}/completion`),
};
