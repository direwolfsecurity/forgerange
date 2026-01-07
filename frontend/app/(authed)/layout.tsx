// frontend/app/(authed)/layout.tsx

"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { AppShell } from "@/components/shell/AppShell";
import type { ScopeContext } from "@/lib/nav/navRegistry";
import {
  resolveCapabilities,
  type UserRole,
} from "@/lib/capabilities/resolveCapabilities";
console.log("AUTHED LAYOUT ACTIVE");

type Me = {
  id: string;
  username: string;
  email: string;
  role: UserRole;
  org_id: string;
  teams: Array<{
    id: string;
    name?: string;
  }>;
};

export default function AuthedLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);

  // ------------------------------------------------------------------
  // Load current user via /api/me
  // ------------------------------------------------------------------
  useEffect(() => {
    let cancelled = false;

    (async () => {
      try {
        const user = (await api.me()) as Me;
        if (!cancelled) setMe(user);
      } 
      catch (err: unknown) {
        if (cancelled) return;

        const msg = err instanceof Error
      ? err.message
      : typeof err === "string"
        ? err
        : "Unknown error";
        setError(msg);

        // Canonical auth failure handling
        if (msg.toLowerCase().includes("unauthorized")) {
          router.replace("/login");
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [router]);

  // ------------------------------------------------------------------
  // Scope Context (Org now, Event later)
  // ------------------------------------------------------------------
  const scopeContext: ScopeContext = useMemo(() => {
    if (!me) return {};
    return {
      orgId: me.org_id,
      // eventId intentionally omitted for now
      // teamId can be inferred later from route or selector
    };
  }, [me]);

  // ------------------------------------------------------------------
  // Capability Resolution
  // ------------------------------------------------------------------
  const capabilities = useMemo(() => {
    if (!me) return [];
    return resolveCapabilities({
      role: me.role,
      scope: scopeContext,
      deploymentMode: "self_hosted", // flip to "saas" when needed
    });
  }, [me, scopeContext]);

  // ------------------------------------------------------------------
  // Render States
  // ------------------------------------------------------------------
  if (error && !me) {
    return (
      <div className="flex h-screen items-center justify-center">
        <div className="text-sm text-destructive">
          Authentication error: {error}
        </div>
      </div>
    );
  }

  if (!me) {
    return (
      <div className="flex h-screen items-center justify-center">
        <div className="text-sm text-muted-foreground">Loading session…</div>
      </div>
    );
  }

  // ------------------------------------------------------------------
  // Authenticated Application Shell
  // ------------------------------------------------------------------
  return (
    <AppShell
      me={me}
      scopeContext={scopeContext}
      capabilities={capabilities}
    >
      {children}
    </AppShell>
  );
}
