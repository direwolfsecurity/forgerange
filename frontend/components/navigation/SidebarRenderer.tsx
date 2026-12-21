"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import * as Icons from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";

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
  /** Icons only, so the page gets more width. The labels show on hover. */
  collapsed?: boolean;
  /** Given on the desktop sidebar: shows the fold/unfold button. */
  onToggle?: () => void;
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
  collapsed = false,
  onToggle,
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

  const itemClass = (extra: string) =>
    [
      "flex items-center gap-2 rounded-md py-2 text-sm",
      collapsed ? "justify-center px-0" : "px-2",
      extra,
    ].join(" ");

  return (
    <aside
      className={[
        "fr-touch-scroll h-full shrink-0 overflow-y-auto overscroll-contain border-r bg-background transition-[width]",
        collapsed ? "w-14" : "w-64",
      ].join(" ")}
    >
      {/* Brand, and the button that folds the menu down to icons */}
      <div
        className={[
          "flex items-center p-4 text-sm font-semibold tracking-wide",
          collapsed ? "justify-center px-2" : "justify-between",
        ].join(" ")}
      >
        {!collapsed && <span>ForgeRange</span>}
        {onToggle && (
          <button
            type="button"
            onClick={onToggle}
            className="rounded-md p-1 text-muted-foreground hover:bg-muted/60 hover:text-foreground"
            aria-label={collapsed ? "Show the menu" : "Fold the menu to icons"}
            title={collapsed ? "Show the menu" : "Fold the menu to icons"}
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" />
            ) : (
              <PanelLeftClose className="h-4 w-4" />
            )}
          </button>
        )}
      </div>

      <nav className={collapsed ? "px-1 pb-4" : "px-2 pb-4"}>
        {sidebarGroups.map(({ group, items }) => (
          <div key={group.id} className={collapsed ? "mb-3 border-t pt-3 first:border-t-0 first:pt-0" : "mb-5"}>
            {!collapsed && (
              <div className="px-2 py-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">
                {group.label}
              </div>
            )}

            <ul className="space-y-1">
              {items.map((item) => {
                const href = item.route(scopeContext);

                const active = href === activeHref;

                const Icon =
                  item.icon
                    ? (Icons[toPascal(item.icon) as keyof typeof Icons] as LucideIcon)
                    : null;

                const disabled = Boolean(item.disabled);
                // Folded: an item with no icon shows its first letter.
                const mark = Icon ? (
                  <Icon className="h-4 w-4 shrink-0" />
                ) : collapsed ? (
                  <span className="w-4 text-center text-xs font-semibold">{item.label.charAt(0)}</span>
                ) : null;
                const body = (
                  <>
                    {mark}
                    {!collapsed && <span>{item.label}</span>}
                    {!collapsed && item.badge && (
                      <span className="ml-auto rounded bg-muted px-1.5 py-0.5 text-[10px]">
                        {item.badge}
                      </span>
                    )}
                  </>
                );
                const tip = collapsed ? `${group.label}: ${item.label}` : undefined;

                return (
                  <li key={item.id}>
                    {disabled ? (
                      <div title={tip} className={itemClass("cursor-not-allowed opacity-50")}>
                        {body}
                      </div>
                    ) : (
                      <Link
                        href={href}
                        title={tip}
                        aria-label={collapsed ? item.label : undefined}
                        className={itemClass(
                          "transition-colors " + (active ? "bg-muted font-medium" : "hover:bg-muted/60"),
                        )}
                      >
                        {body}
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
