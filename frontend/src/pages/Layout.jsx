// src/pages/Layout.jsx
import React from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarHeader,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar";

import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from "@/components/ui/collapsible";

import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuLabel,
} from "@/components/ui/dropdown-menu";

import {
  Trophy,
  Target,
  Users,
  Shield,
  LayoutDashboard,
  Settings,
  DollarSign,
  MessageSquare,
  BookOpen,
  Dumbbell,
  Zap,
  Network,
  Building,
  Server,
  Calendar,
  Award,
  Link as LinkIcon,
  Book,
} from "lucide-react";

const navigationItems = [
  { title: "Dashboard", url: "/dashboard", icon: LayoutDashboard },
  { title: "Learn", url: "/learn", icon: BookOpen },
  { title: "Practice", url: "/practice", icon: Dumbbell },
  { title: "Challenges", url: "/challenges", icon: Target },
  { title: "Resources", url: "/resources", icon: Zap },
  { title: "Banking", url: "/banking", icon: DollarSign },
  { title: "Chat", url: "/chat", icon: MessageSquare },
  { title: "Leaderboard", url: "/leaderboard", icon: Trophy },
  { title: "Teams", url: "/teams", icon: Users },
  { title: "Profile", url: "/profile", icon: Shield },
];

const adminGroups = [
  {
    title: "People",
    items: [
      { title: "Organizations", url: "/admin/organizations", icon: Building },
      { title: "Teams", url: "/admin/teams", icon: Users },
      { title: "Users", url: "/admin/users", icon: Shield },
    ],
  },
  {
    title: "Range",
    items: [
      { title: "Targets", url: "/admin/targets", icon: Target },
      { title: "Proxmox Servers", url: "/admin/proxmox", icon: Server },
      { title: "Routers", url: "/admin/routers", icon: Network },
    ],
  },
  {
    title: "Game",
    items: [
      { title: "Anchors", url: "/admin/anchors", icon: Trophy },
      { title: "Events", url: "/admin/events", icon: Calendar },
      { title: "Leagues", url: "/admin/leagues", icon: Award },
      { title: "Seasons", url: "/admin/seasons", icon: Calendar },
      { title: "Resources", url: "/admin/resources", icon: Zap },
      { title: "Puzzle Chains", url: "/admin/puzzle-chains", icon: LinkIcon },
    ],
  },
  {
    title: "Learning",
    items: [
      { title: "Courses", url: "/admin/courses", icon: BookOpen },
      { title: "Modules", url: "/admin/modules", icon: Book },
      { title: "Practice Boxes", url: "/admin/practice-boxes", icon: Dumbbell },
    ],
  },
  {
    title: "System",
    items: [{ title: "Settings", url: "/admin/settings", icon: Settings }],
  },
];

export default function Layout() {
  const location = useLocation();
  const { user, logout } = useAuth();

  return (
    <SidebarProvider>
      <div className="min-h-screen flex w-full">

        {/* SIDEBAR */}
        <Sidebar className="border-r border-purple-500/20 bg-gray-950">
          <SidebarHeader className="border-b border-purple-500/20 p-6">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 bg-gradient-to-br from-purple-500 to-pink-500 rounded-lg flex items-center justify-center relative">
                <Shield className="w-6 h-6 text-black" />
                <div className="absolute inset-0 bg-purple-500/30 blur-xl rounded-lg"></div>
              </div>
              <div>
                <h2 className="font-bold text-purple-400 text-xl tracking-wider">
                  ForgeRange
                </h2>
                <p className="text-xs text-gray-500">Cyber Training Platform</p>
              </div>
            </div>
          </SidebarHeader>

          <SidebarContent className="p-2">
            <SidebarGroup>
              <SidebarGroupContent>
                <SidebarMenu>
                  {navigationItems.map((item) => (
                    <SidebarMenuItem key={item.title}>
                      <SidebarMenuButton
                        asChild
                        className={`hover:bg-green-500/10 hover:text-green-400 transition-all rounded-lg mb-1 ${
                          location.pathname === item.url
                            ? "bg-green-500/20 text-green-400 border-l-2 border-green-500"
                            : "text-gray-400"
                        }`}
                      >
                        <Link to={item.url} className="flex items-center gap-3 px-3 py-2">
                          <item.icon className="w-4 h-4" />
                          <span>{item.title}</span>
                        </Link>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  ))}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>

            {/* ADMIN ONLY */}
            {user?.role === "admin" && (
              <SidebarGroup className="mt-6">
                <SidebarGroupContent>
                  {adminGroups.map((group) => (
                    <Collapsible key={group.title} className="mb-4">
                      <CollapsibleTrigger className="w-full flex items-center justify-between px-3 py-1 text-xs font-semibold text-gray-400 uppercase tracking-wider hover:text-purple-300 transition">
                        {group.title}
                        <span className="text-purple-400">▼</span>
                      </CollapsibleTrigger>

                      <CollapsibleContent>
                        <SidebarMenu>
                          {group.items.map((item) => (
                            <SidebarMenuItem key={item.title}>
                              <SidebarMenuButton
                                asChild
                                className="text-gray-400 hover:bg-purple-500/10 hover:text-purple-300 transition-all ml-2 rounded-lg"
                              >
                                <Link
                                  to={item.url}
                                  className="flex items-center gap-3 px-3 py-2"
                                >
                                  <item.icon className="w-4 h-4" />
                                  <span>{item.title}</span>
                                </Link>
                              </SidebarMenuButton>
                            </SidebarMenuItem>
                          ))}
                        </SidebarMenu>
                      </CollapsibleContent>
                    </Collapsible>
                  ))}
                </SidebarGroupContent>
              </SidebarGroup>
            )}
          </SidebarContent>
        </Sidebar>

        {/* MAIN CONTENT */}
        <main className="flex-1 flex flex-col overflow-hidden">

          {/* Top bar */}
          <header className="flex justify-end items-center px-6 py-4 border-b border-purple-500/20 bg-gray-900/30 backdrop-blur-md">
            <DropdownMenu>
              <DropdownMenuTrigger className="flex items-center gap-3 cursor-pointer">
                <div className="w-10 h-10 rounded-full bg-purple-500 text-white flex items-center justify-center">
                  {user?.username?.charAt(0).toUpperCase()}
                </div>
                <span className="text-gray-300">{user?.username}</span>
              </DropdownMenuTrigger>

              <DropdownMenuContent className="bg-gray-900 border-purple-500/20 text-gray-200">
                <DropdownMenuLabel>User Menu</DropdownMenuLabel>
                <DropdownMenuSeparator />

                <DropdownMenuItem onClick={() => logout()}>
                  Logout
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </header>

          {/* Page Content (Outlet) */}
          <div className="flex-1 overflow-auto p-6">
            <Outlet />
          </div>

        </main>
      </div>
    </SidebarProvider>
  );
}
