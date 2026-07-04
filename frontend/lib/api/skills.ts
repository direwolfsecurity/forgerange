// frontend/lib/api/skills.ts

import { get } from "./client";

export type SkillCatalogOut = {
  id: string;
  key: string;
  name: string;
  description: string | null;
  framework: string;
  domain: string;
  technique_id: string;
};

export const skillsApi = {
  listCatalog: (q?: string) =>
    get<SkillCatalogOut[]>(
      `/api/read/skills${q ? `?q=${encodeURIComponent(q)}` : ""}`
    ),
};
