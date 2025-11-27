import { AdminSidebar } from "@/components/navigation/AdminSidebar";
import { AdminTopbar } from "@/components/navigation/AdminTopbar";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-screen w-full overflow-hidden">
      <AdminSidebar />

      <div className="flex flex-col flex-1">
        <AdminTopbar />

        <main className="flex-1 overflow-y-auto p-6 bg-fr-bg">
          {children}
        </main>
      </div>
    </div>
  );
}
