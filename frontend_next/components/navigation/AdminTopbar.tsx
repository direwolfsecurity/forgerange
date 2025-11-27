"use client";

import { Menu } from "lucide-react";
import { Sheet, SheetTrigger, SheetContent } from "@/components/ui/sheet";
import { AdminSidebar } from "@/components/navigation/AdminSidebar";
import { UserMenu } from "@/components/navigation/UserMenu";

export function AdminTopbar() {
  return (
    <header
      className="
        h-14 w-full 
        border-b border-fr-border 
        bg-fr-bg/80 
        backdrop-blur-sm 
        flex items-center justify-between 
        px-4 md:px-6
        shadow-fr-soft
      "
    >
      {/* Mobile menu */}
      <div className="md:hidden">
        <Sheet>
          <SheetTrigger>
            <Menu className="h-6 w-6 text-fr-text" />
          </SheetTrigger>

          <SheetContent side="left" className="p-0">
            <AdminSidebar />
          </SheetContent>
        </Sheet>
      </div>

      <div className="text-fr-text font-medium tracking-wide">
        ForgeRange Admin
      </div>

      {/* User menu */}
      <UserMenu />
    </header>
  );
}
