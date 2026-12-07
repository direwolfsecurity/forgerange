"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { forgetSetupCode, recallSetupCode } from "@/lib/auth/setupCode";

const MIN = 10;

// Change your own password. On a first login, "current password" is the
// setup code from your teacher.
export function PasswordForm({
  firstLogin = false,
  onDone,
}: {
  firstLogin?: boolean;
  onDone?: () => void;
}) {
  // First login from /start: the setup code is already typed in.
  const [current, setCurrent] = useState(() => (firstLogin ? recallSetupCode() : ""));
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const problem =
    next.length > 0 && next.length < MIN
      ? `Use at least ${MIN} characters.`
      : again.length > 0 && again !== next
        ? "The two new passwords do not match."
        : null;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (problem || !current || !next) return;
    setSaving(true);
    setError(null);
    try {
      await api.changeMyPassword(current, next);
      setDone(true);
      forgetSetupCode();
      setCurrent("");
      setNext("");
      setAgain("");
      onDone?.();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not change the password";
      setError(msg.replace(/^API error \d+: /, ""));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={save} className="space-y-3 max-w-sm">
      <div className="space-y-1">
        <Label htmlFor="pw-current">{firstLogin ? "Setup code" : "Current password"}</Label>
        <Input
          id="pw-current"
          type="password"
          autoComplete="current-password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor="pw-new">New password</Label>
        <Input
          id="pw-new"
          type="password"
          autoComplete="new-password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
        />
        <p className="text-xs text-muted-foreground">
          At least {MIN} characters. A short sentence is easy to remember.
        </p>
      </div>
      <div className="space-y-1">
        <Label htmlFor="pw-again">New password again</Label>
        <Input
          id="pw-again"
          type="password"
          autoComplete="new-password"
          value={again}
          onChange={(e) => setAgain(e.target.value)}
        />
      </div>
      {(problem || error) && (
        <p className="text-sm text-destructive">{problem ?? error}</p>
      )}
      {done && !firstLogin && <p className="text-sm">Password changed.</p>}
      <Button type="submit" disabled={saving || !!problem || !current || !next || next !== again}>
        {saving ? "Saving…" : firstLogin ? "Set my password" : "Change password"}
      </Button>
    </form>
  );
}
