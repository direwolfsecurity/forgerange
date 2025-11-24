// src/context/AuthContext.jsx
import { createContext, useContext, useEffect, useState } from "react";
import { api } from "@/api/forgerange/base";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  const me = async () => {
    try {
      const res = await api.get("/auth/me");
      return res.data;
    } catch (e) {
      return null;     // IMPORTANT: never throw, never redirect
    }
  };

  useEffect(() => {
    const load = async () => {
      const u = await me();
      setUser(u);
      setIsLoading(false);
    };

    load();
  }, []);

  const login = async (username, password) => {
    const res = await api.post("/auth/login", { username, password });
    const u = await me();
    setUser(u);
    return u;
  };

  const logout = async () => {
    await api.delete("/auth/logout");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
