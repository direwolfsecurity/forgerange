"use client";
import { useEffect, useState } from "react";

export default function Dashboard() {
  const [user, setUser] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const token = localStorage.getItem("access_token");
    if (!token) {
      setError("No token found — please log in again.");
      return;
    }

    fetch("http://192.168.100.202:8000/api/users/me", {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => {
        if (!res.ok) throw new Error("Failed to load user profile");
        return res.json();
      })
      .then(setUser)
      .catch((err) => setError(err.message));
  }, []);

  if (error)
    return (
      <div className="flex justify-center items-center h-screen text-red-400 text-lg">
        ⚠️ {error}
      </div>
    );

  if (!user)
    return (
      <div className="flex justify-center items-center h-screen text-gray-300">
        Loading dashboard...
      </div>
    );

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-900 to-slate-800 text-gray-100 p-8">
      <div className="max-w-4xl mx-auto">
        <h1 className="text-3xl font-bold mb-6">Welcome back, {user.first_name}!</h1>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bg-slate-700 p-6 rounded-2xl shadow">
            <h2 className="text-xl font-semibold mb-2">Profile</h2>
            <p><b>Handle:</b> {user.handle}</p>
            <p><b>Email:</b> {user.email}</p>
            <p><b>Role:</b> {user.role}</p>
          </div>

          <div className="bg-slate-700 p-6 rounded-2xl shadow">
            <h2 className="text-xl font-semibold mb-2">Game Stats</h2>
            <p><b>XP:</b> 0</p>
            <p><b>Rank:</b> Recruit</p>
            <p><b>Member Since:</b> {new Date(user.created_at).toLocaleDateString()}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
