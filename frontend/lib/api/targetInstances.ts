// frontend/lib/api/targetInstances.ts

import { get, post, put, del } from "./client";

/* =========================
 * Types
 * ========================= */

export type TargetInstanceState =
  | "pending"
  | "provisioning"
  | "running"
  | "error";

export interface TargetInstance {
  id: string;
  target_template_id: string;

  experience_id?: string | null;
  participant_id?: string | null;

  state: TargetInstanceState;

  is_persistent: boolean;
  reset_policy?: string | null;

  metadata_json?: Record<string, unknown> | null;

  created_at?: string;
  updated_at?: string;
}


/* =========================
 * API
 * ========================= */

export const targetInstancesApi = {
  listTargetInstances: (params?: { experience_id?: string }) => {
    const qs = params?.experience_id
      ? `?experience_id=${params.experience_id}`
      : "";
    return get<TargetInstance[]>(`/api/target-instances${qs}`);
  },

  getTargetInstance: (id: string) =>
    get<TargetInstance>(`/api/target-instances/${id}`),

  createTargetInstance: (data: Partial<TargetInstance>) =>
    post<Partial<TargetInstance>, TargetInstance>(
      "/api/target-instances",
      data
    ),

  updateTargetInstance: (
    id: string,
    data: Partial<TargetInstance>
  ) =>
    put<Partial<TargetInstance>, TargetInstance>(
      `/api/target-instances/${id}`,
      data
    ),

  deleteTargetInstance: (id: string) =>
    del<void>(`/api/target-instances/${id}`),

  /* -------------------------
   * Provisioning (explicit)
   * ------------------------- */

  provisionTargetInstance: (id: string) =>
    post<void, TargetInstance>(
      `/api/provision/instances/${id}`
    ),
};
