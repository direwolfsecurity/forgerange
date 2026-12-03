// frontend/app/(authed)/layout.tsx

"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { AppShell } from "@/components/shell/AppShell";
import type { ScopeContext, Capability } from "@/lib/nav/navRegistry";
import type { RoleType } from "@/types/auth";
import { PasswordForm } from "@/components/account/PasswordForm";

type Me = {
  id: string;
  username: string;
  email: string;
  role: RoleType;
  org_id: string;
  // First login with a setup code: the API answers almost nothing until the
  // player chooses their own password.
  must_change_password?: boolean;
  avatar_url?: string | null;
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
  const [capabilities, setCapabilities] = useState<Capability[]>([]);
  const [error, setError] = useState<string | null>(null);

  // ------------------------------------------------------------------
  // Load current user + their resolved capabilities (backend-fed —
  // GET /api/me/capabilities, coarse nav/affordance-gating set).
  // ------------------------------------------------------------------
  useEffect(() => {
    let cancelled = false;

    (async () => {
      try {
        const [user, caps] = await Promise.all([
          api.me() as Promise<Me>,
          api.myCapabilities(),
        ]);
        if (cancelled) return;
        setMe(user);
        setCapabilities(caps as Capability[]);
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

  // My account changed (a new picture): fetch /api/me again for the top bar.
  useEffect(() => {
    const refresh = () => {
      api.me().then((user) => setMe(user as Me)).catch(() => undefined);
    };
    window.addEventListener("forgerange:me-changed", refresh);
    return () => window.removeEventListener("forgerange:me-changed", refresh);
  }, []);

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

  if (me.must_change_password) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6">
        <div className="w-full max-w-sm space-y-4">
          <div>
            <h1 className="text-2xl font-semibold">Welcome, {me.username}</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Choose your own password. Type the setup code from your teacher
              first. Nobody else, not even your teacher, will know the new one.
            </p>
          </div>
          <PasswordForm firstLogin onDone={() => window.location.assign("/account/profile")} />
        </div>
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
