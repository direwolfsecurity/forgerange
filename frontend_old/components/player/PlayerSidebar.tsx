"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useCurrentUser } from "@/app/admin/AdminShell";

export default function PlayerSidebar() {
  const user = useCurrentUser();
  const pathname = usePathname();

  if (!user || user.role !== "player") return null;

  const items = [
    { label: "My Experiences", href: "/player/experiences" },
    { label: "My Progress", href: "/player/progress" },
    { label: "Practice", href: "/player/practice" },
  ];

  return (
    <aside
      className="w-64 border-r p-6 space-y-6 relative"
      style={{
        backgroundColor: "var(--fr-sidebar-bg)",
        borderColor: "var(--fr-sidebar-border)",
      }}
    >
      <HexOverlay />

      <h1 className="text-xl font-bold text-[var(--fr-accent)] relative z-10">
        ForgeRange
      </h1>

      <nav className="space-y-2 text-sm relative z-10">
        {items.map(({ label, href }) => (
          <Link
            key={href}
            href={href}
            className={[
              "block rounded px-2 py-1 font-medium transition",
              pathname.startsWith(href)
                ? "text-[var(--fr-accent)] bg-white/5"
                : "text-slate-300 hover:text-[var(--fr-accent)]",
            ].join(" ")}
          >
            {label}
          </Link>
        ))}
      </nav>

      <SidebarFooter
        username={user.username}
        role={user.role}
      />
    </aside>
  );
}

// ------------------------------------------------------------
// Helpers
// ------------------------------------------------------------

function HexOverlay() {
  return (
    <div
      className="absolute inset-0 pointer-events-none"
      style={{
        backgroundImage:
          "linear-gradient(120deg, var(--fr-hex-overlay) 1px, transparent 1px), linear-gradient(60deg, var(--fr-hex-overlay) 1px, transparent 1px)",
        backgroundSize: "35px 20px",
      }}
    />
  );
}

function SidebarFooter({
  username,
  role,
}: {
  username: string;
  role: "admin" | "instructor" | "player" | "observer";
}) {
  return (
    <div className="text-xs text-slate-500 pt-4 border-t border-white/10">
      Logged in as{" "}
      <span className="text-slate-300 font-semibold">{username}</span>
      <br />
      Role: <span className="text-slate-300">{role}</span>
    </div>
  );
}
