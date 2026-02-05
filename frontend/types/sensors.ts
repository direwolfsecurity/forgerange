// frontend/types/sensors.ts

export interface Sensor {
  id: string;
  name: string;
  kind: string;
  description?: string;

  // authoring-relevant semantics
  supported_dimensions: string[];
}
