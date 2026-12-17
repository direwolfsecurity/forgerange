import type { NextConfig } from "next";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

// The git commit these pages are built from, for the version footer
// (components/shell/VersionFooter.tsx). Read from ../.git directly, so no git
// program is needed. FORGERANGE_COMMIT in the environment wins.
function readCommit(): string {
  if (process.env.FORGERANGE_COMMIT) return process.env.FORGERANGE_COMMIT;
  const git = path.resolve(process.cwd(), "..", ".git");
  const read = (p: string) =>
    existsSync(p) ? readFileSync(p, "utf8").trim() : "";
  const head = read(path.join(git, "HEAD"));
  if (!head) return "";
  if (!head.startsWith("ref:")) return head;
  const ref = head.slice(4).trim();
  const loose = read(path.join(git, ref));
  if (loose) return loose;
  for (const line of read(path.join(git, "packed-refs")).split("\n")) {
    const [id, name] = line.trim().split(" ");
    if (name === ref) return id;
  }
  return "";
}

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
  env: {
    NEXT_PUBLIC_FORGERANGE_COMMIT: readCommit(),
    NEXT_PUBLIC_FORGERANGE_BUILT: new Date().toISOString(),
  },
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
