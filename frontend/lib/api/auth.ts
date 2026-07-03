// lib/api/auth.ts
import { get, post, del } from "./client";
import type { CurrentUser } from "@/types/auth";

export const authApi = {
  login: (username: string, password: string): Promise<void> =>
    post("/api/login", { username, password }),

  logout: (): Promise<void> =>
    del("/api/logout"),

  me: (): Promise<CurrentUser> =>
    get<CurrentUser>("/api/me"),

  // Coarse, nav/affordance-gating capability set (backend-resolved).
  // Fine-grained "can I act on THIS resource" gating stays in per-resource
  // policy responses (e.g. the authoring-policy endpoint).
  myCapabilities: (): Promise<string[]> =>
    get<{ capabilities: string[] }>("/api/me/capabilities").then(
      (r) => r.capabilities
    ),
};
