// frontend/lib/api/play.ts
//
// Player-facing anchors (PROVISIONAL; docs/anchor_play_slice_plan.md).
// The player never receives the answer key, flags or rules.

import { get, post } from "./client";
import type { ClaimOutcome } from "./read/sessionCompletion";

export type PlayAnchor = {
  anchor_id: string;
  name: string;
  prompt: string | null;
  claim_type: "observed" | "flag" | "answer";
  /** previously_earned: held from an earlier session; claims still recorded. */
  status: "open" | "awarded" | "previously_earned";
  awarded_at?: string | null;
  attempts_used: number;
  attempts_remaining: number;
  /** A hidden anchor that has been revealed. */
  revealed: boolean;
  reveal_reason?: string | null;
};

export type ClaimIn = {
  value: string;
  /** Optional for flags (one general submit); required for answers. */
  anchor_id?: string | null;
  proof?: string | null;
};

export type ClaimResult = {
  claim_id: string;
  outcome: ClaimOutcome;
  reason: string;
  anchor_id?: string | null;
  anchor_name?: string | null;
  awarded: boolean;
};

export const playApi = {
  listPlayAnchors: (sessionId: string) =>
    get<PlayAnchor[]>(`/api/play/sessions/${sessionId}/anchors`),

  submitClaim: (sessionId: string, data: ClaimIn) =>
    post<ClaimIn, ClaimResult>(`/api/play/sessions/${sessionId}/claims`, data),
};
