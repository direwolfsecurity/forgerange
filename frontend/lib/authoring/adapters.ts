// frontend/lib/authoring/adapters.ts

import type {
  AuthoringPolicy,
  FacetPolicy,
  FacetEditorPolicy,
} from "./types";

/**
 * Normalize a FacetEditorPolicy into a UI-safe shape.
 * This does NOT infer permissions — it only ensures structural completeness.
 */
function normalizeFacetEditorPolicy(
  editor?: FacetEditorPolicy
): FacetEditorPolicy {
  return {
    mode: editor?.mode ?? "read",
    enabled: editor?.enabled ?? false,
    reasons: editor?.reasons ?? [],
  };
}

/**
 * Normalize a single FacetPolicy.
 */
function normalizeFacetPolicy(facet: FacetPolicy): FacetPolicy {
  return {
    status: facet.status,

    editor: normalizeFacetEditorPolicy(facet.editor),

    blocked_by: facet.blocked_by ?? [],

    missing_requirements: facet.missing_requirements ?? [],
  };
}

/**
 * Canonical adapter for AuthoringPolicy.
 *
 * This function is the ONLY place where we defensively normalize
 * backend authoring-policy responses for UI consumption.
 */
export function adaptAuthoringPolicy(
  policy: AuthoringPolicy
): AuthoringPolicy {
  const normalizedFacets: Record<string, FacetPolicy> = {};

  for (const [name, facet] of Object.entries(policy.facets)) {
    normalizedFacets[name] = normalizeFacetPolicy(facet);
  }

  return {
    ...policy,

    facets: normalizedFacets,

    lifecycle: {
      ...policy.lifecycle,
      can_transition_to: policy.lifecycle.can_transition_to ?? {},
    },

    actions: policy.actions ?? {},

    explain: {
      blocking: policy.explain?.blocking ?? [],
      warnings: policy.explain?.warnings ?? [],
      facet_status: policy.explain?.facet_status ?? {},
    },
  };
}
