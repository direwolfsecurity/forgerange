// frontend/lib/api/types/anchorsAuthoring.ts

/* ============================================================
 * Anchor Authoring Types (ForgeRange V2)
 *
 * These types mirror backend authoring schemas exactly.
 * They represent ANCHOR TRUTH — not runtime state, awards,
 * progress, or interpretation.
 * ============================================================
 */

/* ----------------------------
 * Anchor Rules (Authoring)
 * ---------------------------- */

export type AnchorRuleAuthoringOut = {
  id: string;
  match_verb_iri: string | null;
  match_object_iri_prefix: string | null;
  target_instance_id: string | null;
  require_target_instance_id: boolean;
  created_at: string; // ISO timestamp
};

export type AnchorRuleCreate = {
  match_verb_iri?: string | null;
  match_object_iri_prefix?: string | null;
  target_instance_id?: string | null;
  require_target_instance_id?: boolean;
};

export type AnchorRuleOut = AnchorRuleCreate & {
  id: string;
  anchor_id: string;
  created_at: string; // ISO timestamp
};

/* ----------------------------
 * Anchor Context Requirements (Authoring)
 * ---------------------------- */

export type AnchorContextRequirementCreate = {
  skill_id: string;
  dreyfus_level: string;
  min_instruction_scaffolding: string;
  min_environment_ambiguity: string;
};

export type AnchorContextRequirementOut = AnchorContextRequirementCreate & {
  id: string;
  anchor_id: string;
  created_at: string; // ISO timestamp
};

/* ----------------------------
 * Anchors (Authoring)
 * ---------------------------- */

// Player-facing fields (PROVISIONAL; docs/anchor_play_slice_plan.md).
export type AnchorVisibility =
  | "listed"
  | "hidden_until_earned"
  | "hidden_until_debrief";
export type AnchorClaimType = "observed" | "flag" | "answer";
export type AnchorClaimSpec = {
  mode?: "exact" | "regex";
  accepted?: string[];
  normalize?: string[];
};

export type AnchorAuthoringOut = {
  id: string;
  experience_id: string;

  key: string;
  name: string;
  description: string | null;

  enabled: boolean;

  framework_id: string | null;
  dimension_key: string | null;

  assertion_semantics: Record<string, unknown>;

  prompt?: string | null;
  visibility?: AnchorVisibility;
  reveal_reason?: string | null;
  claim_type?: AnchorClaimType;
  /** The answer key. Null for callers who cannot write content. */
  claim_spec?: AnchorClaimSpec | null;

  created_at: string; // ISO timestamp

  rules: AnchorRuleAuthoringOut[];
};

/* ----------------------------
 * Create / Update Payloads
 * ---------------------------- */

export type AnchorAuthoringCreate = {
  experience_id: string;

  key: string;
  name: string;
  description?: string | null;

  enabled?: boolean;

  framework_id?: string | null;
  dimension_key?: string | null;

  assertion_semantics?: Record<string, unknown>;

  prompt?: string | null;
  visibility?: AnchorVisibility;
  reveal_reason?: string | null;
  claim_type?: AnchorClaimType;
  claim_spec?: AnchorClaimSpec;
};

export type AnchorAuthoringUpdate = {
  name?: string | null;
  description?: string | null;
  enabled?: boolean;

  framework_id?: string | null;
  dimension_key?: string | null;

  assertion_semantics?: Record<string, unknown>;

  prompt?: string | null;
  visibility?: AnchorVisibility;
  reveal_reason?: string | null;
  claim_type?: AnchorClaimType;
  claim_spec?: AnchorClaimSpec;
};
