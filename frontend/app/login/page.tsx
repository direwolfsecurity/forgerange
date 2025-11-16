"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

async function handleLogin(e: React.FormEvent) {
  e.preventDefault();
  setError("");

  // 🔥 Debug Log #1 — What we're sending
  console.log("Sending payload:", { username, password });

  try {
    const res = await fetch("http://192.168.100.202:8000/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });

    // 🔥 Debug Log #2 — What backend returns
    console.log("Login response:", res.status, await res.clone().text());

    if (!res.ok) {
      setError("Invalid username or password");
      return;
    }

      const data = await res.json();
      localStorage.setItem("token", data.access_token);

      // Fetch user info
      const who = await fetch("http://192.168.100.202:8000/api/auth/whoami", {
        headers: {
          Authorization: `Bearer ${data.access_token}`,
        },
      });

      if (!who.ok) {
        setError("Authentication error");
        return;
      }

      const user = await who.json();

      // Redirect based on role
      if (user.role === "admin") {
        router.push("/admin/dashboard");
      } else {
        router.push("/dashboard");
      }
    } catch (err) {
      setError("Server error");
    }
  }

  return (
    <div className="flex items-center justify-center min-h-screen bg-gray-900">
      <form
        onSubmit={handleLogin}
        className="bg-gray-800 p-8 rounded-xl shadow-xl w-full max-w-sm space-y-6"
      >
        <h1 className="text-3xl font-bold text-center text-white">ForgeRange Login</h1>

        <div>
          <label className="block text-gray-300 mb-1">Username</label>
          <input
            className="w-full p-2 rounded bg-gray-700 text-white focus:outline-none"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
          />
        </div>

        <div>
          <label className="block text-gray-300 mb-1">Password</label>
          <input
            type="password"
            className="w-full p-2 rounded bg-gray-700 text-white focus:outline-none"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>

        {error && (
          <div className="text-red-400 text-center">{error}</div>
        )}

        <button
          type="submit"
          className="w-full py-2 bg-blue-600 hover:bg-blue-700 text-white rounded transition"
        >
          Log In
        </button>
      </form>
    </div>
  );
}
