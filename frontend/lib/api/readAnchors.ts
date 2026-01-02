// frontend/lib/api/readAnchors.ts

import { get } from "./client";

export type AnchorProgress = {
  anchor_id: string;
  anchor_key: string;
  anchor_name: string;
  anchor_description?: string;

  awarded: boolean;
  awarded_at?: string;

  evidence_record_id?: string;
  evidence_statement_timestamp?: string;

  rule_count: number;
};

export type AnchorTraceRow = {
  anchor_award_id: string;
  awarded_at: string;

  anchor_id: string;
  anchor_key: string;
  anchor_name: string;

  evidence_record_id?: string;
  verb_iri?: string;
  object_iri?: string;
  statement_timestamp?: string;
  target_instance_id?: string;

  rule_id?: string;
  match_verb_iri?: string;
  match_object_iri_prefix?: string;
  rule_target_instance_id?: string;
  require_target_instance_id?: boolean;
};

export type ExperienceState =
  | "not_started"
  | "in_progress"
  | "completed";
export const readAnchorsApi = {
  getAnchorProgress: (
    experienceId: string,
    participantId: string
  ) =>
    get<AnchorProgress[]>(
      `/api/read/experiences/${experienceId}/participants/${participantId}/anchors`
    ),

  getAnchorTrace: (anchorAwardId: string) =>
    get<AnchorTraceRow[]>(
      `/api/read/anchor-awards/${anchorAwardId}/trace`
    ),

  getExperienceState: (
    experienceId: string,
    participantId: string
  ) =>
    get<{ experience_state: ExperienceState }>(
      `/api/read/experiences/${experienceId}/participants/${participantId}/state`
    ),
};
