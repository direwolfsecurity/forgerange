"use client";

import Link from "next/link";
import { useCurrentUser } from "@/app/admin/AdminShell";

export default function AdminSidebar() {
  const user = useCurrentUser();

  const items = [
    { label: "Dashboard", href: "/admin" },
    { label: "Organizations", href: "/admin/organizations" },
    { label: "Teams", href: "/admin/teams" },
    { label: "Users", href: "/admin/users" },
  ];

  return (
    <aside
      className="w-64 border-r p-6 space-y-6 relative"
      style={{
        backgroundColor: "var(--fr-sidebar-bg)",
        borderColor: "var(--fr-sidebar-border)",
      }}
    >
      <div
        className="absolute inset-0 pointer-events-none"
        style={{
          backgroundImage:
            "linear-gradient(120deg, var(--fr-hex-overlay) 1px, transparent 1px), linear-gradient(60deg, var(--fr-hex-overlay) 1px, transparent 1px)",
          backgroundSize: "35px 20px",
        }}
      />

      <h1 className="text-xl font-bold text-[var(--fr-accent)] relative z-10">
        ForgeRange Admin
      </h1>

      <nav className="space-y-3 text-sm relative z-10">
        {items.map(({ label, href }) => (
          <Link
            key={href}
            href={href}
            className="block text-slate-300 hover:text-[var(--fr-accent)] transition font-medium"
          >
            {label}
          </Link>
        ))}
      </nav>

      <div className="text-xs text-slate-500 relative z-10">
        Logged in as{" "}
        <span className="text-slate-300 font-semibold">{user?.username}</span>
        <br />
        Role: {user?.role}
      </div>
    </aside>
  );
}
