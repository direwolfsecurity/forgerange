"use client";

import { useEffect, useState, type ReactNode } from "react";

import { SidebarRenderer } from "@/components/navigation/SidebarRenderer";
import { TopbarRenderer } from "@/components/navigation/TopbarRenderer";

import {
  NAV_GROUPS,
  NAV_ITEMS,
  type ScopeContext,
  type Capability,
} from "@/lib/nav/navRegistry";

import type { RoleType } from "@/types/auth";
import { AppShellContext } from "./AppShellContext";
import { VersionFooter } from "./VersionFooter";
import { LiveStrip } from "@/components/competition/LiveStrip";
import type { LiveEvent } from "@/lib/api/defense";

/**
 * Matches GET /api/me (UserOut)
 */
export type Me = {
  id: string;
  username: string;
  email: string;
  role: RoleType;
  org_id: string;
  avatar_variant?: string;
  avatar_color?: string;
  avatar_url?: string | null;
  teams: Array<{
    id: string;
    name?: string;
  }>;
};

type AppShellProps = {
  me: Me;
  scopeContext: ScopeContext;
  capabilities: Capability[];
  children: ReactNode;
  liveEvents?: LiveEvent[];
  liveRole?: "player" | "white";
};

// Whether the desktop menu is folded down to icons. Remembered in this
// browser only.
const MENU_KEY = "forgerange.menu.collapsed";

export function AppShell({
  me,
  scopeContext,
  capabilities,
  children,
  liveEvents = [],
  liveRole = "player",
}: AppShellProps) {
  const [collapsed, setCollapsed] = useState(false);
  useEffect(() => {
    setCollapsed(window.localStorage.getItem(MENU_KEY) === "1");
  }, []);
  const toggleMenu = () => {
    const next = !collapsed;
    setCollapsed(next);
    window.localStorage.setItem(MENU_KEY, next ? "1" : "0");
  };

  return (
    <AppShellContext.Provider
      value={{ me, scopeContext, capabilities }}
    >
      {/* fr-screen-h: the height the screen really shows (globals.css). */}
      <div className="fr-screen-h flex w-full overflow-hidden">
        {/* Desktop sidebar: it scrolls by itself when the menu is taller
            than the screen (big screens with large text, tablets). */}
        <div className="hidden min-h-0 md:flex">
          <SidebarRenderer
            navItems={NAV_ITEMS}
            navGroups={NAV_GROUPS}
            userCapabilities={capabilities}
            scopeContext={scopeContext}
            collapsed={collapsed}
            onToggle={toggleMenu}
          />
        </div>

        {/* Main column */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          <TopbarRenderer
            me={me}
            capabilities={capabilities}
            scopeContext={scopeContext}
          />

          <LiveStrip events={liveEvents} role={liveRole} />

          <main id="fr-main" className="fr-touch-scroll min-h-0 flex-1 overflow-auto p-4">
            {children}
          </main>
          <VersionFooter className="border-t border-border" />
        </div>
      </div>
    </AppShellContext.Provider>
  );
}

