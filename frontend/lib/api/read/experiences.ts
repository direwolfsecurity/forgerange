// frontend/lib/api/read/experiences.ts

import { get } from "../client";

export const readExperiencesApi = {
  getExperienceValidation: (experienceId: string) =>
    get(`/api/read/experiences/${experienceId}/validation`),
};
