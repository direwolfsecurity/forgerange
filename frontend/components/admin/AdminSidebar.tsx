"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import clsx from "clsx";

const navItems = [
  { name: "Dashboard", href: "/admin" },
  { name: "Anchors", href: "/admin/anchors" },
  { name: "Teams", href: "/admin/teams" },
  { name: "Users", href: "/admin/users" },
  { name: "Events", href: "/admin/events" },
  { name: "Routers", href: "/admin/routers" },
  { name: "Targets", href: "/admin/targets" },
  { name: "Proxmox", href: "/admin/proxmox" },
];

export default function AdminSidebar() {
  const pathname = usePathname();

  return (
    <aside className="w-64 bg-black border-r border-gray-800 p-6 flex flex-col">
      <h1 className="text-3xl font-bold text-green-400 mb-10">ForgeRange</h1>

      <nav className="flex flex-col gap-2">
        {navItems.map((item) => {
          const isActive =
            pathname === item.href ||
            (item.href !== "/admin" && pathname.startsWith(item.href));

          return (
            <Link
              key={item.href}
              href={item.href}
              className={clsx(
                "px-4 py-2 rounded-lg font-medium transition-colors",
                isActive
                  ? "bg-green-500 text-black"
                  : "text-gray-300 hover:bg-gray-800 hover:text-white"
              )}
            >
              {item.name}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}

