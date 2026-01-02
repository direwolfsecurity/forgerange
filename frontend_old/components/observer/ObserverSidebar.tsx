"use client";

import { useCurrentUser } from "@/app/admin/AdminShell";

export default function ObserverSidebar() {
  const user = useCurrentUser();
  if (!user || user.role !== "observer") return null;

  return (
    <aside
      className="w-64 border-r p-6 space-y-6 relative"
      style={{
        backgroundColor: "var(--fr-sidebar-bg)",
        borderColor: "var(--fr-sidebar-border)",
      }}
    >
      <h1 className="text-xl font-bold text-[var(--fr-accent)] relative z-10">
        ForgeRange Observer
      </h1>

      <p className="text-sm text-slate-400 relative z-10">
        Read-only access.
      </p>

      <div className="text-xs text-slate-500 relative z-10 pt-4 border-t border-white/10">
        Logged in as{" "}
        <span className="text-slate-300 font-semibold">{user.username}</span>
        <br />
        Role: <span className="text-slate-300">{user.role}</span>
      </div>
    </aside>
  );
}
