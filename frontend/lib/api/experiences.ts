// lib/api/experiences.ts
import { get, post, put } from "./client";

/* ======================================================
 * Lifecycle Types
 * ====================================================== */

export type ExperienceLifecycleState =
  | "draft"
  | "measurable"
  | "publishable"
  | "operational"
  | "archived";

export type ExperienceLifecycleTransitionCommand = {
  to_state: ExperienceLifecycleState;
  reason?: string | null;
  request_id?: string | null;
  expected_from_state?: ExperienceLifecycleState | null;
  include_validation?: boolean;
};

export type ExperienceLifecycleTransitionOut = {
  experience_id: string;
  transition_id: string;
  from_state: ExperienceLifecycleState;
  to_state: ExperienceLifecycleState;
  actor_user_id: string;
  actor_org_id: string;
  reason?: string | null;
  request_id?: string | null;
  occurred_at: string;
  validation?: unknown; // tighten later once typed
};

export type ExperienceLifecycleOut = {
  experience_id: string;
  current_state: ExperienceLifecycleState;
  updated_at: string;
};

/* ======================================================
 * Experience Types
 * ====================================================== */

export type ExperienceFrameworkLink = {
  framework_id: string;
  is_primary: boolean;
  notes?: string | null;
};

export type FrameworksFacetUpdate = {
  frameworks: ExperienceFrameworkLink[];
};

export type ExperienceOut = {
  id: string;
  name: string;
  description?: string | null;
  mode?: string | null;
  lifecycle_state?: ExperienceLifecycleState;
  start_time?: string | null;
  end_time?: string | null;
  org_id: string;
  created_at?: string;
  updated_at?: string;

  // Option 1: always present (possibly empty)
  frameworks: ExperienceFrameworkLink[];
};

/* ======================================================
 * API
 * ====================================================== */

export const experiencesApi = {
  // ---- Lifecycle ----

  getLifecycle: (experienceId: string) =>
    get<ExperienceLifecycleOut>(
      `/api/experiences/${experienceId}/lifecycle`
    ),

  listLifecycleTransitions: (experienceId: string) =>
    get<{
      experience_id: string;
      transitions: ExperienceLifecycleTransitionOut[];
    }>(`/api/experiences/${experienceId}/lifecycle/transitions`),

  transitionLifecycle: (
    experienceId: string,
    cmd: ExperienceLifecycleTransitionCommand
  ) =>
    post<
      ExperienceLifecycleTransitionCommand,
      ExperienceLifecycleTransitionOut
    >(`/api/experiences/${experienceId}/lifecycle/transition`, cmd),

  // ---- Listing ----

  list: () =>
    get<ExperienceOut[]>("/api/experiences"),

  // ---- Read single experience ----
  get: (experienceId: string) =>
    get<ExperienceOut>(`/api/experiences/${experienceId}`),

  // ---- Frameworks Facet (Option 1) ----

  updateFrameworksFacet: (
    experienceId: string,
    payload: FrameworksFacetUpdate
  ) =>
    put<FrameworksFacetUpdate, void>(
  `/api/experiences/${experienceId}/facets/frameworks`,
  payload
)

};
