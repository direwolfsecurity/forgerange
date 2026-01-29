import { get } from "./client";

export type FrameworkOut = {
  id: string;
  key: string;
  name: string;
  type: string;
  version?: string | null;
};

export const frameworksApi = {
  // ✅ only route that exists in Phase 1
  list: () =>
    get<FrameworkOut[]>("/api/read/frameworks"),
};
