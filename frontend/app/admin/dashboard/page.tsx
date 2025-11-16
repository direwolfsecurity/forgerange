"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

export default function AdminDashboard() {
  const router = useRouter();
  const [user, setUser] = useState<any>(null);

  function logout() {
    localStorage.removeItem("token");
    router.push("/login");
  }

  useEffect(() => {
    const jwt = localStorage.getItem("token");
    if (!jwt) return;

    fetch("http://192.168.100.202:8000/api/auth/whoami", {
      headers: { Authorization: `Bearer ${jwt}` },
    })
      .then((res) => {
        if (res.status === 401) {
          logout();
        }
        return res.json();
      })
      .then((data) => setUser(data));
  }, []);

  return (
    <div className="p-10">
      <div className="flex justify-between items-center">
        <h1 className="text-4xl font-bold mb-4">Admin Dashboard</h1>

        <button
          onClick={logout}
          className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-lg"
        >
          Logout
        </button>
      </div>

      {user ? (
        <pre className="bg-gray-900 text-green-400 p-4 rounded">
          {JSON.stringify(user, null, 2)}
        </pre>
      ) : (
        <p>Loading...</p>
      )}
    </div>
  );
}
