"use client";

import { createContext, useContext } from "react";
import type { Me } from "./AppShell";
import type { ScopeContext, Capability } from "@/lib/nav/navRegistry";

export type AppShellContextValue = {
  me: Me;
  scopeContext: ScopeContext;
  capabilities: Capability[];
};

export const AppShellContext =
  createContext<AppShellContextValue | null>(null);

export function useAppShell() {
  const ctx = useContext(AppShellContext);
  if (!ctx) {
    throw new Error("useAppShell must be used within AppShell");
  }
  return ctx;
}
