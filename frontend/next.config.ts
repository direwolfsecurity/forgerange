import type { NextConfig } from "next";

// The backend's URL. Read when the app is built (rewrites are fixed at build
// time), from frontend/.env.local or the environment. See .env.example.
//
// Empty means "same site": the pages call /api/... on the address they were
// loaded from, and nginx sends /api and /uploads to the backend (the
// classroom server). Then there is nothing to rewrite here.
const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

const nextConfig: NextConfig = {
  async rewrites() {
    if (!API_BASE) return [];
    return [
      {
        source: "/uploads/:path*",
        destination: `${API_BASE}/uploads/:path*`,
      },
    ];
  },
};

export default nextConfig;
