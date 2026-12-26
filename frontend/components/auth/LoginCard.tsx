"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Image from "next/image";
import Link from "next/link";

import { api } from "@/lib/api";
import { needsPhoneCode, plainError } from "@/lib/api/auth";
import { normalizeSetupCode, rememberSetupCode } from "@/lib/auth/setupCode";

// The login card, in two wordings:
//   "password" (/login): username + password.
//   "setup"    (/start): a player's first time, alias + setup code.
// Both call the same login: a setup code IS the player's password until
// they choose their own (the (authed) layout then shows only that form).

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

const inputClass = `
  w-full
  bg-[var(--fr-bg-alt)]
  border border-[var(--fr-border)]
  text-[var(--fr-text)]
  rounded-lg px-3 py-2
  focus:ring-2 focus:ring-[var(--fr-blue)] focus:border-[var(--fr-blue)]
  transition
`;

export function LoginCard({ mode }: { mode: "password" | "setup" }) {
  const router = useRouter();
  const setup = mode === "setup";
  const [username, setUsername] = useState("");
  const [secret, setSecret] = useState("");
  const [code, setCode] = useState("");
  const [askCode, setAskCode] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    // Aliases are lowercase; forgive a capital letter on the first login.
    const name = setup ? username.trim().toLowerCase() : username.trim();
    const pass = setup ? normalizeSetupCode(secret) : secret;
    try {
      await api.login(name, pass, code);
      if (setup) rememberSetupCode(pass);
      const next = new URLSearchParams(window.location.search).get("next") ?? "";
      // Part of signing in to a team's Proxmox server: carry on where it stopped.
      if (next.startsWith("/api/proxmox-signin/")) window.location.assign(next);
      else router.replace("/");
    } catch (err) {
      if (needsPhoneCode(err)) {
        // The password was right. The first time, asking is enough.
        if (askCode) setError(plainError(err, ""));
        setAskCode(true);
        setCode("");
        return;
      }
      if (err instanceof Error && err.message.startsWith("API error 429")) {
        setError(plainError(err, ""));
        return;
      }
      setError(
        setup
          ? "That username and setup code do not match. Check the code with your teacher. If you already chose a password, use Log in instead."
          : "Invalid username or password"
      );
    } finally {
      setBusy(false);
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

        {setup && (
          <div className="mb-6 text-left">
            <h1 className="text-2xl font-bold" style={{ color: "var(--fr-text)" }}>
              First time here?
            </h1>
            <p className="mt-1 text-sm" style={{ color: "var(--fr-text-muted)" }}>
              Type your username and the setup code from your teacher. Next you
              choose your own password.
            </p>
          </div>
        )}

        {error && (
          <div className="mb-4 text-[var(--fr-error)] text-sm text-left" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4 text-left">
          <div>
            <label
              htmlFor="login-username"
              className="block text-sm font-medium mb-1"
              style={{ color: "var(--fr-text-muted)" }}
            >
              Username
            </label>
            <input
              id="login-username"
              type="text"
              autoComplete="username"
              autoCapitalize="none"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className={inputClass}
            />
          </div>

          <div>
            <label
              htmlFor="login-secret"
              className="block text-sm font-medium mb-1"
              style={{ color: "var(--fr-text-muted)" }}
            >
              {setup ? "Setup code" : "Password"}
            </label>
            <input
              id="login-secret"
              // The setup code is shown so players can check what they typed.
              type={setup ? "text" : "password"}
              autoComplete={setup ? "one-time-code" : "current-password"}
              autoCapitalize="none"
              spellCheck={false}
              placeholder={setup ? "abcd-efgh-jkmn" : undefined}
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              className={`${inputClass} ${setup ? "font-mono" : ""}`}
            />
          </div>

          {askCode && (
            <div>
              <label
                htmlFor="login-code"
                className="block text-sm font-medium mb-1"
                style={{ color: "var(--fr-text-muted)" }}
              >
                Code from your phone
              </label>
              <input
                id="login-code"
                autoFocus
                autoComplete="one-time-code"
                autoCapitalize="none"
                spellCheck={false}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className={`${inputClass} font-mono`}
              />
              <p className="mt-1 text-xs" style={{ color: "var(--fr-text-muted)" }}>
                Lost your phone? Type one of your recovery codes.
              </p>
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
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
              disabled:opacity-60
            "
          >
            {busy ? "Checking…" : setup ? "Continue" : "Login"}
          </button>
        </form>

        <p className="mt-4 text-sm text-left" style={{ color: "var(--fr-text-muted)" }}>
          {setup ? (
            <>
              Already chose your password?{" "}
              <Link href="/login" className="underline" style={{ color: "var(--fr-blue)" }}>
                Log in
              </Link>
            </>
          ) : (
            <>
              Have a setup code from your teacher?{" "}
              <Link href="/start" className="underline" style={{ color: "var(--fr-blue)" }}>
                Start here
              </Link>
            </>
          )}
        </p>

        <TrustRootHint />
      </div>
    </div>
  );
}
