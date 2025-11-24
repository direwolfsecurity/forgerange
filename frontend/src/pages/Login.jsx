// src/pages/Login.jsx
import { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  const from = location.state?.from?.pathname || "/dashboard";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    try {
      await login(username, password);
      navigate(from, { replace: true });
    } catch {
      setError("Login failed. Check your credentials.");
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-black via-slate-900 to-purple-900">
      <div className="w-full max-w-md bg-black/70 border border-purple-500/40 rounded-2xl p-8 shadow-[0_0_30px_rgba(168,85,247,0.5)]">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-purple-500 to-pink-500 flex items-center justify-center">
            <span className="text-black font-bold text-xl">FR</span>
          </div>
          <div>
            <h1 className="text-2xl font-bold text-purple-200">ForgeRange</h1>
            <p className="text-xs text-gray-400">Admin & Player Console</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm text-gray-300 mb-1">Username</label>
            <input
              type="text"
              className="w-full px-3 py-2 rounded-lg bg-gray-900 border border-purple-500/40 text-gray-100 focus:outline-none focus:ring-2 focus:ring-purple-400"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              required
            />
          </div>

          <div>
            <label className="block text-sm text-gray-300 mb-1">Password</label>
            <input
              type="password"
              className="w-full px-3 py-2 rounded-lg bg-gray-900 border border-purple-500/40 text-gray-100 focus:outline-none focus:ring-2 focus:ring-purple-400"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              required
            />
          </div>

          {error && <p className="text-sm text-red-400">{error}</p>}

          <button
            type="submit"
            className="w-full mt-2 py-2 rounded-lg bg-gradient-to-r from-purple-500 to-pink-500 text-black font-semibold hover:from-purple-400 hover:to-pink-400 transition-colors"
          >
            Log In
          </button>
        </form>
      </div>
    </div>
  );
}
