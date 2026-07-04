// lib/api/sensors.ts

import { get, post, patch, del } from "./client";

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
 * Authoring types
 */

export type Sensor = {
  id: string;
  key: string;
  type: string;
  display_name: string;
  version: string | null;
  emits_json: Record<string, unknown>;
  limitations_json: Record<string, unknown>;
  metadata_json: Record<string, unknown>;
  created_at: string;
};

export type CreateSensorPayload = {
  key: string;
  type: string;
  display_name: string;
  version?: string | null;
  emits_json?: Record<string, unknown>;
  limitations_json?: Record<string, unknown>;
  metadata_json?: Record<string, unknown>;
};

export type UpdateSensorPayload = Partial<Omit<CreateSensorPayload, "key">>;

export type SensorDimensionSupport = {
  sensor_id: string;
  dimension_key: string;
  role: string;
  confidence_ceiling: number;
  assumptions_json: Record<string, unknown>;
};

export type AddSensorDimensionSupportPayload = {
  dimension_key: string;
  role: string;
  confidence_ceiling: number;
  assumptions_json?: Record<string, unknown>;
};

/*
 * Public Sensors API (exported via lib/api/index.ts → api.*)
 */

export const sensorsApi = {
  getByExperience: (experienceID: string) =>
    get<SensorsForExperienceResponse>(
      `/api/read/sensors/by-experience/${experienceID}`
    ),

  listSensors: () => get<Sensor[]>("/api/sensors"),
  getSensor: (id: string) => get<Sensor>(`/api/sensors/${id}`),
  createSensor: (payload: CreateSensorPayload) =>
    post<CreateSensorPayload, Sensor>("/api/sensors", payload),
  updateSensor: (id: string, payload: UpdateSensorPayload) =>
    patch<UpdateSensorPayload, Sensor>(`/api/sensors/${id}`, payload),
  deleteSensor: (id: string) => del<void>(`/api/sensors/${id}`),

  listSensorDimensionSupport: (sensorId: string) =>
    get<SensorDimensionSupport[]>(`/api/sensors/${sensorId}/dimension-support`),
  addSensorDimensionSupport: (
    sensorId: string,
    payload: AddSensorDimensionSupportPayload
  ) =>
    post<AddSensorDimensionSupportPayload, SensorDimensionSupport>(
      `/api/sensors/${sensorId}/dimension-support`,
      payload
    ),
  deleteSensorDimensionSupport: (sensorId: string, dimensionKey: string) =>
    del<void>(`/api/sensors/${sensorId}/dimension-support/${dimensionKey}`),
};
