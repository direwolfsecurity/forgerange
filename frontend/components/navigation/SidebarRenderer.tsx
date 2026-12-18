"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import * as Icons from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type {
  Capability,
  NavGroup,
  NavItem,
  Scope,
  ScopeContext,
} from "@/lib/nav/navRegistry";

/* ============================================================
 * Props
 * ============================================================
 */

type Props = {
  navItems: NavItem[];
  navGroups: NavGroup[];
  userCapabilities: Capability[];
  scopeContext: ScopeContext;
};

/* ============================================================
 * Capability + Scope Guards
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
      return true;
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
 * Sidebar Renderer
 * ============================================================
 */

export function SidebarRenderer({
  navItems,
  navGroups,
  userCapabilities,
  scopeContext,
}: Props) {
  const pathname = usePathname();

  /* ---------------- Filter visible sidebar items ---------------- */

  const visibleItems = navItems.filter((item) => {
    if (item.placement !== "sidebar") return false;
    if (!hasCapabilities(item, userCapabilities)) return false;
    if (!hasScope(item, scopeContext)) return false;
    if (item.visibleWhen && !item.visibleWhen(scopeContext)) return false;
    return true;
  });

  /* ---------------- Group + order ---------------- */

  const sidebarGroups = navGroups
    .filter((g) => g.placement === "sidebar")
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
    <aside className="fr-touch-scroll h-full w-64 shrink-0 overflow-y-auto overscroll-contain border-r bg-background">
      {/* Brand */}
      <div className="p-4 text-sm font-semibold tracking-wide">
        ForgeRange
      </div>

      <nav className="px-2 pb-4">
        {sidebarGroups.map(({ group, items }) => (
          <div key={group.id} className="mb-5">
            <div className="px-2 py-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
              {group.label}
            </div>

            <ul className="space-y-1">
              {items.map((item) => {
                const href = item.route(scopeContext);

                const active =
                  href === "/"
                    ? pathname === "/"
                    : pathname === href ||
                      pathname.startsWith(href + "/");

                const Icon =
                  item.icon
                    ? (Icons[toPascal(item.icon) as keyof typeof Icons] as LucideIcon)
                    : null;


                const disabled = Boolean(item.disabled);

                return (
                  <li key={item.id}>
                    {disabled ? (
                      <div
                        className={[
                          "flex items-center gap-2 rounded-md px-2 py-2 text-sm",
                          "cursor-not-allowed opacity-50",
                        ].join(" ")}
                      >
                        {Icon && <Icon className="h-4 w-4" />}
                        <span>{item.label}</span>
                        {item.badge && (
                          <span className="ml-auto rounded bg-muted px-1.5 py-0.5 text-[10px]">
                            {item.badge}
                          </span>
                        )}
                      </div>
                    ) : (
                      <Link
                        href={href}
                        className={[
                          "flex items-center gap-2 rounded-md px-2 py-2 text-sm transition-colors",
                          active
                            ? "bg-muted font-medium"
                            : "hover:bg-muted/60",
                        ].join(" ")}
                      >
                        {Icon && <Icon className="h-4 w-4" />}
                        <span>{item.label}</span>
                        {item.badge && (
                          <span className="ml-auto rounded bg-muted px-1.5 py-0.5 text-[10px]">
                            {item.badge}
                          </span>
                        )}
                      </Link>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
    </aside>
  );
}

/* ============================================================
 * Utilities
 * ============================================================
 */

/**
 * Converts "bar-chart" → "BarChart"
 * Matches lucide-react export names
 */
function toPascal(icon: string): string {
  return icon
    .split("-")
    .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
    .join("");
}
