// src/pages/admin/Users.jsx
import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/forgerange/base";
import { useAuth } from "@/context/AuthContext";

export default function Users() {
  const { user, isLoading: authLoading } = useAuth();

  // -------------------------
  // AUTH DEBUG
  // -------------------------
  console.log("AUTH LOADING:", authLoading);
  console.log("AUTH USER:", user);

  // -------------------------
  // USERS QUERY
  // -------------------------
  const {
    data: users,
    error,
    isLoading,
  } = useQuery({
    queryKey: ["users"],
    queryFn: async () => {
      console.log("▶️ Fetching /users …");
      const res = await api.get("/users");
      console.log("✔️ /users response:", res.data);
      return res.data;
    },
    enabled: !!user && user.role === "admin",   // IMPORTANT
  });

  // -------------------------
  // MOUNT DEBUG
  // -------------------------
  useEffect(() => {
    console.log("📌 Users.jsx mounted");
  }, []);

  // -------------------------
  // AUTH GUARD
  // -------------------------
  if (authLoading) {
    return <div className="p-6 text-gray-400">Loading session…</div>;
  }

  if (!user || user.role !== "admin") {
    return (
      <div className="p-6 text-red-400">
        Not enough permissions (role = {user?.role || "none"})
      </div>
    );
  }

  // -------------------------
  // LOADING & ERROR
  // -------------------------
  if (isLoading) {
    return <div className="p-6 text-gray-400">Loading /users…</div>;
  }

  if (error) {
    console.error("❌ USERS ERROR:", error);
    return (
      <div className="p-6 text-red-400">
        Failed to load /users — see console & backend logs.
      </div>
    );
  }

  // -------------------------
  // RENDER
  // -------------------------
  return (
    <div className="p-6 space-y-4">
      <h1 className="text-2xl text-purple-200 font-bold">Users (Debug Mode)</h1>

      <div className="text-gray-400 text-sm">
        <p>Authenticated as: <strong>{user.username}</strong></p>
        <p>Role: {user.role}</p>
        <p>Backend users returned: {users?.length ?? 0}</p>
      </div>

      <div className="border border-purple-500/30 rounded-lg p-4 text-gray-300">
        <h2 className="text-purple-300 mb-2">Raw Users Data</h2>
        <pre className="text-xs bg-black/30 p-3 rounded-lg overflow-auto">
{JSON.stringify(users, null, 2)}
        </pre>
      </div>

      <div className="border border-purple-500/30 rounded-lg p-4">
        <h2 className="text-purple-300 mb-2">Users Table</h2>
        <table className="w-full text-left text-gray-300 text-sm">
          <thead className="border-b border-purple-500/40">
            <tr>
              <th className="py-2">Username</th>
              <th className="py-2">Email</th>
              <th className="py-2">Role</th>
            </tr>
          </thead>
          <tbody>
            {users && users.length > 0 ? (
              users.map(u => (
                <tr key={u.id} className="border-b border-purple-500/10">
                  <td className="py-2">{u.username}</td>
                  <td className="py-2">{u.email}</td>
                  <td className="py-2">{u.role}</td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={3} className="py-4 text-center text-gray-500">
                  No users returned by backend
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
