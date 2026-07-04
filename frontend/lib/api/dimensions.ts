// lib/api/dimensions.ts

import { get } from "./client";

/*
 * Endpoint-specific response types
 * (API-local; do NOT import these in pages/components)
 */

export type DimensionForExperience = {
  key: string;
  name: string;
  description: string;
  metadata_json: Record<string, unknown>;
};

export type DimensionsForExperienceResponse = {
  experience_id: string;
  dimensions: DimensionForExperience[];
};

/*
 * Public Dimensions API
 */

export const dimensionsApi = {
  getByExperience: (experienceID: string) =>
    get<DimensionsForExperienceResponse>(
      `/api/read/experiences/${experienceID}/dimensions`
    ),

  listAll: () => get<DimensionForExperience[]>("/api/read/dimensions"),
};
