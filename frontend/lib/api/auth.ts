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
};
