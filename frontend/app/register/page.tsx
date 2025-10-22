"use client";
import { useState } from "react";

export default function RegisterPage() {
  const [formData, setFormData] = useState({
    handle: "",
    password: "",
    first_name: "",
    last_name: "",
    email: "",
  });

  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setMessage(null);

    try {
      const res = await fetch("http://192.168.100.202:8000/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(formData),
      });

      const data = await res.json();
      if (res.ok) {
        setMessage(`✅ Registration successful! Welcome, ${data.handle}.`);
        setFormData({ handle: "", password: "", first_name: "", last_name: "", email: "" });
      } else {
        setMessage(`❌ ${data.detail || "Registration failed."}`);
      }
    } catch (err) {
      setMessage("❌ Network error — could not reach backend.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-slate-900 to-slate-700">
      <div className="bg-white/10 backdrop-blur-xl p-8 rounded-2xl shadow-2xl w-full max-w-md">
        <h1 className="text-3xl font-bold text-center text-white mb-6">ForgeRange Registration</h1>

        <form onSubmit={handleSubmit} className="space-y-4">
          <input
            type="text"
            name="first_name"
            placeholder="First Name"
            value={formData.first_name}
            onChange={handleChange}
            required
            className="w-full p-3 rounded bg-slate-800 text-white placeholder-gray-400"
          />
          <input
            type="text"
            name="last_name"
            placeholder="Last Name"
            value={formData.last_name}
            onChange={handleChange}
            required
            className="w-full p-3 rounded bg-slate-800 text-white placeholder-gray-400"
          />
          <input
            type="email"
            name="email"
            placeholder="Email Address"
            value={formData.email}
            onChange={handleChange}
            required
            className="w-full p-3 rounded bg-slate-800 text-white placeholder-gray-400"
          />
          <input
            type="text"
            name="handle"
            placeholder="Player Handle"
            value={formData.handle}
            onChange={handleChange}
            required
            className="w-full p-3 rounded bg-slate-800 text-white placeholder-gray-400"
          />
          <input
            type="password"
            name="password"
            placeholder="Password"
            value={formData.password}
            onChange={handleChange}
            required
            className="w-full p-3 rounded bg-slate-800 text-white placeholder-gray-400"
          />

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3 bg-indigo-600 hover:bg-indigo-700 rounded text-white font-semibold transition"
          >
            {loading ? "Registering..." : "Create Account"}
          </button>
        </form>

        {message && (
          <div
            className={`mt-4 text-center p-3 rounded ${
              message.startsWith("✅") ? "bg-green-600/70 text-white" : "bg-red-600/70 text-white"
            }`}
          >
            {message}
          </div>
        )}
      </div>
    </div>
  );
}
