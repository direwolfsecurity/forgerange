import { get, post } from "./client";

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

export const experiencesApi = {
  getLifecycle: (experienceId: string) =>
    get<ExperienceLifecycleOut>(`/api/experiences/${experienceId}/lifecycle`),

  listLifecycleTransitions: (experienceId: string) =>
    get<{ experience_id: string; transitions: ExperienceLifecycleTransitionOut[] }>(
      `/api/experiences/${experienceId}/lifecycle/transitions`
    ),

  transitionLifecycle: (experienceId: string, cmd: ExperienceLifecycleTransitionCommand) =>
    post<ExperienceLifecycleTransitionCommand, ExperienceLifecycleTransitionOut>(
  `/api/experiences/${experienceId}/lifecycle/transition`,
  cmd
    ),
};
