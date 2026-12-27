"use client";

// Put the flag helper on a team's Proxmox server (or update it). It writes the
// event's flags into the team's VMs and containers. ForgeRange logs in over SSH
// once for this, with root's password: used once, never saved.

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { HostKey } from "@/lib/api/coreBuilds";
import type { TeamServer } from "@/lib/api/teamProxmox";

export function FlagHelperDialog({ server, onClose }: { server: TeamServer; onClose: (changed: boolean) => void }) {
  const [hostKey, setHostKey] = useState<HostKey | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const https = window.location.protocol === "https:";

  useEffect(() => {
    api
      .readHostKey(server.address ?? "")
      .then(setHostKey)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not reach the server over SSH"));
  }, [server.address]);

  async function install() {
    if (!hostKey) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.installFlagHelper(server.asset_id, {
        password,
        ssh_fingerprint: hostKey.fingerprint,
        site: window.location.origin,
      });
      if (result.installed) setDone(true);
      else setError(`The helper isn't running. The server said: ${result.error}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open || busy ? undefined : onClose(done))}>
      <DialogContent className="sm:max-w-xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Flag helper: {server.name}</DialogTitle>
        </DialogHeader>

        {done ? (
          <div role="status" className="space-y-2 text-sm">
            <p className="text-base font-medium">The flag helper is running.</p>
            <p>
              In an event, open Defense scoring and add a flag. You can now pick one of this server&apos;s VMs or
              containers, and the flag is put there for you.
            </p>
          </div>
        ) : (
          <form
            id="flag-helper"
            className="min-w-0 space-y-3 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              void install();
            }}
          >
            <p>
              A small program on this server that puts event flags into the team&apos;s VMs and containers, changes them
              during the event and puts back any that were deleted. It doesn&apos;t use the team&apos;s network. It does
              nothing until an event has a flag for this server.
            </p>
            {!https && <p role="alert">This needs ForgeRange on HTTPS. Open this page at its https:// address first.</p>}
            <div className="space-y-1">
              <p>{server.address} presents this SSH key:</p>
              <code className="block break-all text-xs">{hostKey?.fingerprint ?? "Reading…"}</code>
              {hostKey && (
                <p className="text-muted-foreground">
                  To compare, run <code>{hostKey.check_command}</code> in the server&apos;s shell.
                </p>
              )}
            </div>
            <div className="space-y-1">
              <Label htmlFor="fh-pw">Password of root</Label>
              <Input
                id="fh-pw"
                type="password"
                autoComplete="off"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">Used once. ForgeRange never saves it.</p>
            </div>
          </form>
        )}

        {error && (
          <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm break-words">
            {error}
          </div>
        )}

        <DialogFooter>
          {done ? (
            <Button onClick={() => onClose(true)}>Close</Button>
          ) : (
            <Button type="submit" form="flag-helper" disabled={busy || !https || !hostKey || !password}>
              {busy ? "Installing…" : "The key matches: install it"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
