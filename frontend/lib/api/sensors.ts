// lib/api/sensors.ts

import { get } from "./client";
import { Sensor } from "@/types/sensors";

/*
 * Endpoint-specific response types
 * (API-local; do NOT import these in pages/components)
 */

export type SensorDimensionBinding = {
  dimension_key: string;
  role: string;
  confidence_ceiling: number;
  assumptions: unknown;
};

export type SensorForExperience = {
  id: string;
  key: string;
  type: string;
  display_name: string;
  version: string | null;
  dimensions: SensorDimensionBinding[];
};

export type SensorsForExperienceResponse = {
  experience_id: string;
  sensors: SensorForExperience[];
};

/*
 * Public Sensors API (exported via lib/api/index.ts → api.*)
 */

export const sensorsApi = {
  listSensors: () => get<Sensor[]>("/api/sensors"),

  getByExperience: (experienceID: string) =>
    get<SensorsForExperienceResponse>(
      `/api/read/sensors/by-experience/${experienceID}`
    ),
};
