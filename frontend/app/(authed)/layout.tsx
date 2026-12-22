// frontend/app/(authed)/layout.tsx

"use client";

import { useEffect, useMemo, useState } from "react";
import { usePathname, useRouter } from "next/navigation";

import { api } from "@/lib/api";
import { AppShell } from "@/components/shell/AppShell";
import { COMPETITION_REDIRECTS, type ScopeContext, type Capability } from "@/lib/nav/navRegistry";
import type { LiveEvent } from "@/lib/api/defense";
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
  const pathname = usePathname();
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
  // Competition mode (menu plan, Tim 2026-12-18): PER PLAYER. A player whose
  // team is in a running or paused defense event gets the event menu; anyone
  // who manages events (the teacher) keeps the full menu. Checked every 30 s,
  // so the normal menu comes back soon after the white cell presses End.
  // ------------------------------------------------------------------
  const [liveEvents, setLiveEvents] = useState<LiveEvent[]>([]);
  const [multiOrg, setMultiOrg] = useState(false);
  const managesEvents = capabilities.includes("*") || capabilities.includes("event:manage");
  const canCompete = Boolean(me) && capabilities.length > 0 && !managesEvents && !me?.must_change_password;

  useEffect(() => {
    if (!canCompete) {
      setLiveEvents([]);
      return;
    }
    let cancelled = false;
    const load = () => {
      api.getMyLiveEvents()
        .then((rows) => { if (!cancelled) setLiveEvents(rows ?? []); })
        .catch(() => undefined);
    };
    load();
    const timer = window.setInterval(load, 30_000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [canCompete]);

  // The white cell's strip: live events this person manages.
  const [whiteEvents, setWhiteEvents] = useState<LiveEvent[]>([]);
  const runsEvents = Boolean(me) && managesEvents && !me?.must_change_password;
  useEffect(() => {
    if (!runsEvents) {
      setWhiteEvents([]);
      return;
    }
    let cancelled = false;
    const load = () => {
      api.getLiveEventsIRun()
        .then((rows) => { if (!cancelled) setWhiteEvents(rows ?? []); })
        .catch(() => undefined);
    };
    load();
    const timer = window.setInterval(load, 30_000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [runsEvents]);

  useEffect(() => {
    if (!me || me.must_change_password) return;
    api.getServerVersion()
      .then((v) => setMultiOrg(v?.org_mode !== "single"))
      .catch(() => undefined);
  }, [me]);

  // Play > Economy shows only when the class has one.
  const [hasEconomy, setHasEconomy] = useState(false);
  useEffect(() => {
    if (!me || me.must_change_password) return;
    const load = () => {
      api.myEconomy()
        .then((e) => setHasEconomy((e?.resources.length ?? 0) > 0))
        .catch(() => undefined);
    };
    load();
    window.addEventListener("forgerange:economy-changed", load);
    return () => window.removeEventListener("forgerange:economy-changed", load);
  }, [me]);

  // Two live events at once: the newest one drives the menu; the event page
  // offers the others.
  const live = liveEvents[0];

  // Learn, Paths and Practice send a player in a live event to the event page.
  useEffect(() => {
    if (!live || !pathname) return;
    if (COMPETITION_REDIRECTS.some((p) => pathname === p || pathname.startsWith(p + "/"))) {
      router.replace(`/events/${live.event_id}/team`);
    }
  }, [live, pathname, router]);

  // ------------------------------------------------------------------
  // Scope Context
  // ------------------------------------------------------------------
  const scopeContext: ScopeContext = useMemo(() => {
    if (!me) return {};
    return {
      orgId: me.org_id,
      multiOrg,
      hasEconomy,
      liveEvent: live
        ? { eventId: live.event_id, teamId: live.team_id ?? "", eventName: live.event_name }
        : undefined,
    };
  }, [me, multiOrg, hasEconomy, live]);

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
      liveEvents={canCompete ? liveEvents : whiteEvents}
      liveRole={canCompete ? "player" : "white"}
    >
      {children}
    </AppShell>
  );
}
