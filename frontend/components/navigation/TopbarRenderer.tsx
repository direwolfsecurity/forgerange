"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import * as Icons from "lucide-react";
import { Menu } from "lucide-react";

import { Sheet, SheetTrigger, SheetContent } from "@/components/ui/sheet";
import { SidebarRenderer } from "@/components/navigation/SidebarRenderer";
import { UserMenu } from "@/components/navigation/UserMenu";

import {
  NAV_ITEMS,
  NAV_GROUPS,
  type NavItem,
  type Capability,
  type Scope,
  type ScopeContext,
} from "@/lib/nav/navRegistry";

import type { Me } from "@/components/shell/AppShell";
import type { LucideIcon } from "lucide-react";

/* ============================================================
 * Props
 * ============================================================
 */

export type TopbarRendererProps = {
  me: Me;
  capabilities: Capability[];
  scopeContext: ScopeContext;
};

/* ============================================================
 * Guards (same semantics as SidebarRenderer)
 * ============================================================
 */

function hasCapabilities(item: NavItem, caps: Capability[]): boolean {
  if (!item.requiredCapabilities.length) return true;
  const set = new Set(caps);
  if (set.has("*")) return true; // platform-admin wildcard, mirrors backend has_capability
  return item.requiredCapabilities.every((c) => set.has(c));
}

function scopeSatisfied(scope: Scope, ctx: ScopeContext): boolean {
  switch (scope) {
    case "global":
    case "self":
      return true;
    case "org":
      return Boolean(ctx.orgId);
    case "event":
      return Boolean(ctx.eventId);
    case "team":
      return Boolean(ctx.teamId);
    default:
      return false;
  }
}

function hasScope(item: NavItem, ctx: ScopeContext): boolean {
  const scopes = Array.isArray(item.scope) ? item.scope : [item.scope];
  return scopes.some((s) => scopeSatisfied(s, ctx));
}

/* ============================================================
 * Topbar Renderer
 * ============================================================
 */

export function TopbarRenderer({
  me,
  capabilities,
  scopeContext,
}: TopbarRendererProps) {
  const pathname = usePathname();

  /* ---------------- Visible topbar items ---------------- */

  const visibleItems = NAV_ITEMS.filter((item) => {
    if (item.placement !== "topbar") return false;
    if (!hasCapabilities(item, capabilities)) return false;
    if (!hasScope(item, scopeContext)) return false;
    if (item.visibleWhen && !item.visibleWhen(scopeContext)) return false;
    return true;
  });

  const topbarGroups = NAV_GROUPS
    .filter((g) => g.placement === "topbar")
    .sort((a, b) => a.order - b.order)
    .map((group) => ({
      group,
      items: visibleItems
        .filter((i) => i.group === group.id)
        .sort((a, b) => a.order - b.order),
    }))
    .filter((g) => g.items.length > 0);

  /* ---------------- Render ---------------- */

  return (
    <header className="flex h-14 items-center justify-between border-b border-fr-border bg-fr-bg/80 px-4 backdrop-blur-sm shadow-fr-soft">
      {/* Mobile menu */}
      <div className="md:hidden">
        <Sheet>
          <SheetTrigger aria-label="Open navigation">
            <Menu className="h-6 w-6 text-fr-text" />
          </SheetTrigger>

          <SheetContent side="left" className="p-0">
            <SidebarRenderer
              navItems={NAV_ITEMS}
              navGroups={NAV_GROUPS}
              userCapabilities={capabilities}
              scopeContext={scopeContext}
            />
          </SheetContent>
        </Sheet>
      </div>

      {/* Left: Brand + topbar nav */}
      <div className="flex items-center gap-4">
        <div className="text-sm font-semibold tracking-wide text-fr-text">
          ForgeRange
        </div>

        {topbarGroups.map(({ group, items }) => (
          <div key={group.id} className="hidden md:flex items-center gap-2">
            {items.map((item) => {
              const href = item.route(scopeContext);
              const active =
                pathname === href || pathname.startsWith(href + "/");

              const Icon =
                item.icon
                  ? (Icons[toPascal(item.icon) as keyof typeof Icons] as LucideIcon)
                  : null;


              return (
                <Link
                  key={item.id}
                  href={href}
                  className={[
                    "flex items-center gap-1.5 rounded-md px-2 py-1.5 text-sm transition-colors",
                    active
                      ? "bg-muted font-medium"
                      : "hover:bg-muted/60",
                  ].join(" ")}
                >
                  {Icon && <Icon className="h-4 w-4" />}
                  <span>{item.label}</span>
                  {item.badge && (
                    <span className="ml-1 rounded bg-muted px-1.5 py-0.5 text-[10px]">
                      {item.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </div>
        ))}
      </div>

      {/* Right: User */}
      <UserMenu me={me} />
    </header>
  );
}

/* ============================================================
 * Utilities
 * ============================================================
 */

function toPascal(icon: string): string {
  return icon
    .split("-")
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join("");
}
