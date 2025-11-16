// app/admin/layout.tsx
import AdminSidebar from "@/components/admin/AdminSidebar";
import AdminTopbar from "@/components/admin/AdminTopbar";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="hex-grid-bg flex min-h-screen bg-black text-white">
      <AdminSidebar />

      <div className="flex flex-col flex-1 relative z-20">
        <AdminTopbar />
        <main className="p-6">{children}</main>
      </div>
    </div>
  );
}

