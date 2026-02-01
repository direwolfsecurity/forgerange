// frontend/lib/authoring/types.ts

/* ============================================================
 * Lifecycle
 * ============================================================ */

export type LifecycleState =
  | "draft"
  | "measurable"
  | "publishable"
  | "operational"
  | "archived";

export type FacetStatus = "green" | "yellow" | "red";

/* ============================================================
 * Policy Reasoning
 * ============================================================ */

export type PolicyReason = {
  code: string;
  message: string;
};

/* ============================================================
 * Lifecycle Transition Policy
 * ============================================================ */

export type TransitionPolicy = {
  allowed: boolean;
  reasons: PolicyReason[];
};

export type AuthoringLifecycle = {
  current: LifecycleState;

  /**
   * Explicit, server-authoritative transition affordances.
   * Frontend must never infer these.
   */
  can_transition_to: Record<LifecycleState, TransitionPolicy>;
};

/* ============================================================
 * Facet Editor Policy (UI-facing, read-only)
 * ============================================================ */

export type EditorMode = "edit" | "read" | "locked";

/**
 * Editor affordances for a facet.
 * This describes WHAT the UI may do, not WHY.
 */
export type FacetEditorPolicy = {
  /**
   * High-level editor state.
   * - edit   → user may make changes (once saving exists)
   * - read   → visible but not editable
   * - locked → structurally or policy blocked
   */
  mode: EditorMode;

  /**
   * Convenience flag for UI controls.
   * Must be consistent with `mode`.
   */
  enabled: boolean;

  /**
   * Human-readable reasons explaining why editing
   * is restricted or disabled.
   */
  reasons: PolicyReason[];
};

/* ============================================================
 * Facet Policy (Canonical)
 * ============================================================ */

export type FacetPolicy = {
  /**
   * Validation-derived health indicator.
   */
  status: FacetStatus;

  /**
   * Editor affordances (policy-driven).
   */
  editor: FacetEditorPolicy;

  /**
   * Facets that block this facet from becoming editable.
   * Used for explainability and UI guidance.
   */
  blocked_by?: string[];

  /**
   * Structural requirements that are missing.
   * Informational only; never enforced client-side.
   */
  missing_requirements?: string[];
};

/* ============================================================
 * Explainability
 * ============================================================ */

export type AuthoringPolicyExplain = {
  blocking: Array<{
    facet: string;
    reason: string;
    [k: string]: unknown;
  }>;

  warnings: Array<{
    facet: string;
    reason: string;
    [k: string]: unknown;
  }>;

  /**
   * Snapshot of facet validation status for explain panels.
   */
  facet_status: Record<string, FacetStatus>;
};

/* ============================================================
 * Root Authoring Policy
 * ============================================================ */

export type AuthoringPolicy = {
  lifecycle: AuthoringLifecycle;

  /**
   * Facet-level policy, keyed by canonical facet name.
   */
  facets: Record<string, FacetPolicy>;

  /**
   * High-level actions (e.g. lifecycle transitions).
   * These are NOT facet edits.
   */
  actions: Record<
    string,
    {
      enabled: boolean;
      reasons: PolicyReason[];
    }
  >;

  /**
   * Global explainability surface.
   */
  explain: AuthoringPolicyExplain;
};
// frontend/lib/authoring/types.ts

export type LifecycleView =
  | "draft"
  | "measurable"
  | "publishable"
  | "operational";
