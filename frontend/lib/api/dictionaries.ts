// frontend/lib/api/dictionaries.ts

import { get } from "./client"; // ✔ correct


export type DictionaryItem = {
  id: string;
  label: string;
  description?: string | null;
};

export type MitreTactic = DictionaryItem;

export type MitreTechnique = DictionaryItem & {
  tactic_id?: string | null;
};

export type MitreSubtechnique = DictionaryItem & {
  technique_id?: string | null;
};

export const dictionaries = {
  async targetTypes(): Promise<DictionaryItem[]> {
    return get("/api/dictionaries/target-types");
  },

  async industries(): Promise<DictionaryItem[]> {
    return get("/api/dictionaries/industries");
  },

  async services(): Promise<DictionaryItem[]> {
    return get("/api/dictionaries/services");
  },

  async dreyfusLevels(): Promise<DictionaryItem[]> {
    return get("/api/dictionaries/dreyfus-levels");
  },

  async sensorTypes(): Promise<DictionaryItem[]> {
    return get("/api/dictionaries/sensor-types");
  },

  async sensorDimensionRoles(): Promise<DictionaryItem[]> {
    return get("/api/dictionaries/sensor-dimension-roles");
  },

  mitre: {
    async tactics(): Promise<MitreTactic[]> {
      return get("/api/dictionaries/mitre/tactics");
    },

    async techniques(tacticId?: string): Promise<MitreTechnique[]> {
      const suffix = tacticId
        ? `?tactic_id=${encodeURIComponent(tacticId)}`
        : "";
      return get(`/api/dictionaries/mitre/techniques${suffix}`);
    },

    async subtechniques(techniqueId?: string): Promise<MitreSubtechnique[]> {
      const suffix = techniqueId
        ? `?technique_id=${encodeURIComponent(techniqueId)}`
        : "";
      return get(
        `/api/dictionaries/mitre/subtechniques${suffix}`,
      );
    },
  },
};
