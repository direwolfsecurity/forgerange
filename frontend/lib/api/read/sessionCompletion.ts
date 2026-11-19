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
  /** The exact version that produced the award, even if since retired. */
  anchor_version?: number;
  retired?: boolean;
  awarded: boolean;
  awarded_at?: string | null;
  /** Earned in an earlier session; not an award of this one, but held. */
  previously_earned?: boolean;
  previously_earned_at?: string | null;
  prompt?: string | null;
  claim_type?: "observed" | "flag" | "answer";
  visibility?: "listed" | "hidden_until_earned" | "hidden_until_debrief";
  /** Set when a hidden anchor is shown: why it was hidden. */
  reveal_reason?: string | null;
};

export type ClaimOutcome =
  | "accepted"
  | "rejected"
  | "already_awarded"
  | "contradiction"
  | "rate_limited";

export type ClaimAttempt = {
  id: string;
  created_at: string;
  claim_type: "flag" | "answer";
  value_text: string;
  proof_text?: string | null;
  outcome: ClaimOutcome;
  reason?: string | null;
  anchor_id?: string | null;
  anchor_name?: string | null;
};

export type ContradictionNote = {
  claim_id: string;
  at: string;
  message: string;
  /** Staff only; null for the student. */
  flag_owner_session_id?: string | null;
  flag_owner_participant_id?: string | null;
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

  claims: ClaimAttempt[];
  contradictions: ContradictionNote[];
};

export const readSessionCompletionApi = {
  getSessionCompletion: (sessionId: string) =>
    get<SessionCompletion>(`/api/read/sessions/${sessionId}/completion`),
};
