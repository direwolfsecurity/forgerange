"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import * as Icons from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { navItemVisible } from "@/lib/nav/navRegistry";
import type { Capability, NavGroup, NavItem, ScopeContext } from "@/lib/nav/navRegistry";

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

  const visibleItems = navItems.filter(
    (item) => item.placement === "sidebar" && navItemVisible(item, userCapabilities, scopeContext),
  );

  // Only the closest match is highlighted (Inventory /admin/range must not
  // light up on /admin/range/health).
  const matches = (href: string) =>
    href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href + "/");
  const activeHref = visibleItems
    .map((i) => i.route(scopeContext))
    .filter(matches)
    .sort((x, y) => y.length - x.length)[0];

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

                const active = href === activeHref;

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
