// src/api/forgerange/auth.js
import { api } from "./base";

export const Auth = {
  login: async ({ username, password }) => {
    const res = await api.post("/auth/login", { username, password });
    return res.data;
  },

  me: async () => {
    try {
      const res = await api.get("/auth/me");
      return res.data;
    } catch {
      return null;
    }
  },

  logout: async () => {
    await api.delete("/auth/logout");
  },
};
