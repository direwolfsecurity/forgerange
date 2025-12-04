/* eslint-disable @typescript-eslint/no-explicit-any */

"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { adminNavigation } from "@/lib/nav/admin-nav";
import {
  Users,
  Building2,
  Users2,
  Target,
  Server,
  Network,
  Calendar,
  Flag,
  Book,
  Cpu,
} from "lucide-react";
import { cn } from "@/lib/utils";

const iconMap: Record<string, any> = {
  users: Users,
  "users-group": Users2,
  building: Building2,
  target: Target,
  server: Server,
  network: Network,
  calendar: Calendar,
  flag: Flag,
  book: Book,
  cpu: Cpu,
};

export function AdminSidebar() {
  const pathname = usePathname();

  return (
    <aside
      className="
        hidden md:flex md:flex-col 
        w-64 h-screen 
        border-r border-fr-border 
        bg-fr-bg-alt/80 
        backdrop-blur-sm
        shadow-fr-soft
      "
    >
      {/* Logo */}
     <div className="flex items-center gap-3 px-4 py-6 border-b border-fr-border/60">
  {/* Hex-shaped neon ForgeRange logo */}
  <div
    className="fr-hex-wrap fr-team-glow h-10 w-10"
    style={{ ["--team-color" as any]: "#1c89ff" }} // ForgeRange blue for glow
  >
    <div className="fr-hex w-full h-full overflow-hidden border border-fr-border shadow-fr-soft bg-black/40">
      <img
        src="/forgerange.svg"
        alt="ForgeRange Logo"
        className="w-full h-full object-contain"
      />
    </div>
  </div>

  <span className="text-lg font-semibold text-fr-text tracking-wide">
    ForgeRange
  </span>
</div>



      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-4 py-4 space-y-6">
        {adminNavigation.map((section) => (
          <div key={section.label}>
            <h4 className="px-2 mb-2 text-xs uppercase tracking-wide text-fr-text-muted">
              {section.label}
            </h4>

            <ul className="space-y-1">
              {section.items.map((item) => {
                const Icon = iconMap[item.icon];
                const active = pathname.startsWith(item.href);

                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      className={cn(
                        `
                        group flex items-center gap-3 
                        px-3 py-2 rounded-md
                        text-sm font-medium
                        transition-all

                        text-fr-text-muted
                        hover:text-fr-text 
                        hover:bg-fr-bg-alt
                        `,
                        active &&
                          `
                          text-fr-text 
                          bg-fr-gradient 
                          shadow-fr-soft
                          hover:brightness-110
                          `
                      )}
                    >
                      <Icon className="h-4 w-4" />
                      {item.name}
                    </Link>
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
