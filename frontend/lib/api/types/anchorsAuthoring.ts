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
  created_at: string; // ISO timestamp
};

/* ----------------------------
 * Anchors (Authoring)
 * ---------------------------- */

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
};

export type AnchorAuthoringUpdate = {
  name?: string | null;
  description?: string | null;
  enabled?: boolean;

  framework_id?: string | null;
  dimension_key?: string | null;

  assertion_semantics?: Record<string, unknown>;
};
