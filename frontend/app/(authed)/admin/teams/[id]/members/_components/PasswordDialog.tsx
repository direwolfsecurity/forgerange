"use client";

// A teacher gives a player a new password: type one now, or make a one-time
// setup code so the player chooses their own at the next login.

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { TeamMember } from "@/lib/types";

const MIN_PASSWORD = 10;

export function PasswordDialog({ member, onClose }: { member: TeamMember; onClose: () => void }) {
  const name = member.user.username;
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [code, setCode] = useState<string | null>(null);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setBusy(false);
    }
  }

  const done = saved || code !== null;

  return (
    <Dialog open onOpenChange={(open) => (open || busy ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Change password: {name}</DialogTitle>
        </DialogHeader>

        {done ? (
          <div role="status" className="space-y-2 text-sm">
            {code ? (
              <>
                <p>
                  Setup code for <strong>{name}</strong>, shown once:
                </p>
                <p className="font-mono text-lg">{code}</p>
                <p>They log in with it, then choose their own password.</p>
              </>
            ) : (
              <p>
                The password for <strong>{name}</strong> is changed. The old one no longer works.
              </p>
            )}
          </div>
        ) : (
          <form
            id="member-password"
            className="space-y-3 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              void run(async () => {
                await api.resetUserPassword(member.user_id, password);
                setPassword("");
                setSaved(true);
              });
            }}
          >
            <div className="space-y-1">
              <Label htmlFor="member-pw">New password</Label>
              <Input
                id="member-pw"
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">At least {MIN_PASSWORD} characters.</p>
            </div>
            <p className="text-muted-foreground">
              Or make a one-time setup code, and {name} chooses their own password at the next login.
            </p>
          </form>
        )}

        {error && (
          <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
            {error}
          </div>
        )}

        <DialogFooter>
          {done ? (
            <Button onClick={onClose}>Close</Button>
          ) : (
            <>
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => void run(async () => setCode((await api.newSetupCode(member.user_id)).setup_code))}
              >
                Make a setup code
              </Button>
              <Button type="submit" form="member-password" disabled={busy || password.length < MIN_PASSWORD}>
                Change password
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
