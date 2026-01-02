"use client";

import {
  useEffect,
  useState,
  createContext,
  useContext,
} from "react";
import { useRouter, usePathname } from "next/navigation";
import { api } from "@/lib/api";

// Sidebars (role-specific)
import AdminSidebar from "@/components/admin/AdminSidebar";
import InstructorSidebar from "@/components/instructor/InstructorSidebar";
import PlayerSidebar from "@/components/player/PlayerSidebar";
import ObserverSidebar from "@/components/observer/ObserverSidebar";

type User = {
  id: string;
  username: string;
  role: "admin" | "instructor" | "player" | "observer";
  email: string | null;
};

const CurrentUserContext = createContext<User | null>(null);
export function useCurrentUser() {
  return useContext(CurrentUserContext);
}

// ------------------------------------------------------------
// Role → Sidebar mapping (V2 LOCKED)
// ------------------------------------------------------------

function SidebarForRole({ user }: { user: User }) {
  switch (user.role) {
    case "admin":
      return <AdminSidebar />;
    case "instructor":
      return <InstructorSidebar />;
    case "player":
      return <PlayerSidebar />;
    case "observer":
      return <ObserverSidebar />;
    default:
      return null;
  }
}

// ------------------------------------------------------------
// Admin Shell
// ------------------------------------------------------------

export default function AdminShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();

  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [dropdownOpen, setDropdownOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      try {
        const me = (await api.me()) as User;
        if (!cancelled) setUser(me);
      } catch {
        if (!cancelled) router.replace("/login");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    run();
    return () => {
      cancelled = true;
    };
  }, [router]);

  async function handleLogout() {
    try {
      await api.logout();
    } catch {}
    router.replace("/login");
  }

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[var(--fr-bg)] text-[var(--fr-heading)]">
        Checking authentication…
      </div>
    );
  }

  if (!user) return null;

  // Breadcrumbs (unchanged)
  const crumbs = pathname
    .split("/")
    .filter(Boolean)
    .slice(1) // remove "admin"
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1));

  return (
    <CurrentUserContext.Provider value={user}>
      <div className="flex min-h-screen bg-[var(--fr-bg)] text-[var(--fr-text)]">

        {/* ROLE-SPECIFIC SIDEBAR */}
        <SidebarForRole user={user} />

        {/* MAIN AREA */}
        <div className="flex-1 flex flex-col">

          {/* TOP BAR */}
          <div
            className="w-full px-6 py-4 border-b bg-white flex items-center justify-between shadow-sm"
            style={{ borderColor: "#E5E7EB" }}
          >
            {/* Breadcrumbs */}
            <div className="text-sm text-gray-500">
              {crumbs.length === 0 ? (
                <span>Dashboard</span>
              ) : (
                <>
                  <span className="text-gray-400">Dashboard / </span>
                  {crumbs.join(" / ")}
                </>
              )}
            </div>

            {/* User Dropdown */}
            <div className="relative">
              <button
                onClick={() => setDropdownOpen((v) => !v)}
                className="px-3 py-2 bg-[var(--fr-accent)] hover:bg-[var(--fr-accent-hover)] text-white rounded-md text-sm font-medium"
              >
                {user.username} ▾
              </button>

              {dropdownOpen && (
                <div className="absolute right-0 mt-2 w-44 bg-white border rounded-md shadow-lg z-50">
                  <a
                    href="#"
                    className="block px-4 py-2 text-sm text-gray-700 hover:bg-gray-100"
                  >
                    Settings (coming soon)
                  </a>

                  <button
                    onClick={handleLogout}
                    className="w-full text-left px-4 py-2 text-sm text-red-600 hover:bg-red-50"
                  >
                    Logout
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* PAGE CONTENT */}
          <main className="flex-1 p-8">{children}</main>
        </div>
      </div>
    </CurrentUserContext.Provider>
  );
}
