"use client";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { api } from "@/lib/api";                // <-- ADD THIS
import { LogOut, Settings, User } from "lucide-react";
import { useRouter } from "next/navigation";

export function UserMenu() {
  const router = useRouter();

  const handleLogout = async () => {
    try {
      await api.logout();                      // <-- FIXED (uses 8000 backend)
      router.push("/login");
    } catch (err) {
      console.error("Logout error:", err);
    }
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button className="flex items-center gap-2 focus:outline-none">
          <Avatar className="h-8 w-8 border border-fr-border shadow-fr-soft bg-fr-bg-alt">
            <AvatarFallback className="bg-fr-bg-alt text-fr-text-muted">
              U
            </AvatarFallback>
          </Avatar>
        </button>
      </DropdownMenuTrigger>

      <DropdownMenuContent
        side="bottom"
        align="end"
        className="
          w-48
          bg-fr-card 
          text-fr-text 
          border border-fr-border 
          shadow-fr-soft
          rounded-xl
          backdrop-blur-md
        "
      >
        <DropdownMenuLabel className="text-fr-text-muted text-xs">
          Account
        </DropdownMenuLabel>

        <DropdownMenuSeparator className="bg-fr-border/60" />

        <DropdownMenuGroup>
          <DropdownMenuItem
            onClick={() => router.push("/admin/profile")}
            className="cursor-pointer hover:bg-fr-bg-alt focus:bg-fr-bg-alt"
          >
            <User className="mr-2 h-4 w-4" />
            Profile
          </DropdownMenuItem>

          <DropdownMenuItem
            onClick={() => router.push("/admin/settings")}
            className="cursor-pointer hover:bg-fr-bg-alt focus:bg-fr-bg-alt"
          >
            <Settings className="mr-2 h-4 w-4" />
            Settings
          </DropdownMenuItem>
        </DropdownMenuGroup>

        <DropdownMenuSeparator className="bg-fr-border/60" />

        <DropdownMenuItem
          onClick={handleLogout}
          className="cursor-pointer text-fr-error hover:text-red-400 hover:bg-fr-bg-alt focus:bg-fr-bg-alt"
        >
          <LogOut className="mr-2 h-4 w-4" />
          Logout
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
