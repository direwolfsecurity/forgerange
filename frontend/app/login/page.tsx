"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import { api } from "@/lib/api";

// First visit: the browser does not trust the range root yet. /trust/ is
// served by nginx over plain HTTP (install.sh --ca-root), so this link works
// even before the root is installed.
function TrustRootHint() {
  return (
    <div
      className="mt-6 pt-4 border-t border-[var(--fr-border)] text-left text-sm"
      style={{ color: "var(--fr-text-muted)" }}
    >
      <p className="font-medium" style={{ color: "var(--fr-text)" }}>
        First time on this computer?
      </p>
      <p className="mt-1">
        If your browser said this site is &ldquo;not secure&rdquo;, install the range certificate
        once, then reopen the browser.
      </p>
      <a
        href="/trust/"
        onClick={(e) => {
          // Plain HTTP on purpose: it works before the root is trusted.
          e.preventDefault();
          window.location.href = `http://${window.location.hostname}/trust/`;
        }}
        className="mt-2 inline-block underline"
        style={{ color: "var(--fr-blue)" }}
      >
        Download the certificate and the steps
      </a>
    </div>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    try {
      await api.login(username, password);
      router.replace("/");
    } catch (err: unknown) {
  console.error("Login error:", err);
  setError("Invalid username or password");
}

  }

  return (
    <div
      className="min-h-screen flex items-center justify-center"
      style={{
        backgroundColor: "var(--fr-bg)",
        backgroundImage:
          "linear-gradient(120deg, var(--fr-border) 1px, transparent 1px), linear-gradient(60deg, var(--fr-border) 1px, transparent 1px)",
        backgroundSize: "35px 20px",
      }}
    >
      <div className="
        bg-[var(--fr-card)]
        border border-[var(--fr-border)]
        shadow-fr-soft
        rounded-2xl
        p-10
        w-[400px]
        text-center
      ">
        
        {/* LOGO */}
        <div className="flex justify-center mb-6">
          <Image
            src="/forgerange_transparent.png"
            alt="ForgeRange Logo"
            width={120}
            height={120}
            priority
            className="rounded-md"
          />
        </div>

        <h1
          className="text-2xl font-bold mb-6"
          style={{ color: "var(--fr-accent)" }}
        >
          
        </h1>

        {error && (
          <div className="mb-4 text-[var(--fr-error)] text-sm">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4 text-left">
          <div>
            <label
              className="block text-sm font-medium mb-1"
              style={{ color: "var(--fr-text-muted)" }}
            >
              Username
            </label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="
                w-full
                bg-[var(--fr-bg-alt)]
                border border-[var(--fr-border)]
                text-[var(--fr-text)]
                rounded-lg px-3 py-2
                focus:ring-2 focus:ring-[var(--fr-blue)] focus:border-[var(--fr-blue)]
                transition
              "
            />
          </div>

          <div>
            <label
              className="block text-sm font-medium mb-1"
              style={{ color: "var(--fr-text-muted)" }}
            >
              Password
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="
                w-full
                bg-[var(--fr-bg-alt)]
                border border-[var(--fr-border)]
                text-[var(--fr-text)]
                rounded-lg px-3 py-2
                focus:ring-2 focus:ring-[var(--fr-blue)] focus:border-[var(--fr-blue)]
                transition
              "
            />
          </div>

          <button
            type="submit"
            className="
              w-full
              py-2
              rounded-lg
              font-medium
              text-[var(--primary-foreground)]
              bg-[var(--fr-blue)]
              hover:bg-[var(--fr-blue-mid)]
              transition
              shadow-fr-glow
            "
          >
            Login
          </button>
        </form>

        <TrustRootHint />
      </div>
    </div>
  );
}
