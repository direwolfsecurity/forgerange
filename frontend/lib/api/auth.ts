// lib/api/auth.ts
import { get, post, del } from "./client";

export const authApi = {
  login: (username: string, password: string) =>
    post("/api/login", { username, password }),

  logout: () => del("/api/logout"),

  me: () => get("/api/me"),
};
