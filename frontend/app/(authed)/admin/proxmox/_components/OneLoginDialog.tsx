"use client";

// One login for a team server: students get in through ForgeRange, with no
// Proxmox password of their own. Turning it on (or off) changes the server's
// sign-in settings, so it asks for the root password: used once, never saved.

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { OneLoginResult, TeamServer } from "@/lib/api/teamProxmox";

export function OneLoginDialog({ server, onClose }: { server: TeamServer; onClose: (changed: boolean) => void }) {
  const turnOff = server.one_login;
  const [fingerprint, setFingerprint] = useState("");
  const [username, setUsername] = useState("root@pam");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<OneLoginResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const done = result !== null && !result.error;

  useEffect(() => {
    api
      .readFingerprint(server.address ?? "")
      .then((r) => setFingerprint(r.fingerprint))
      .catch((err) => setError(err instanceof Error ? err.message : "Could not reach the server"));
  }, [server]);

  async function save() {
    setBusy(true);
    setError(null);
    setResult(null);
    const login = { username: username.trim(), password, fingerprint };
    try {
      setResult(
        turnOff
          ? await api.turnOffOneLogin(server.asset_id, login)
          : await api.turnOnOneLogin(server.asset_id, { ...login, site: window.location.origin }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(open) => (open || busy ? undefined : onClose(result !== null))}>
      <DialogContent className="sm:max-w-xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {turnOff ? "Turn off one login" : "One login"}: {server.name}
          </DialogTitle>
        </DialogHeader>

        {done ? (
          <div role="status" className="space-y-2 text-sm">
            <p className="text-base font-medium">One login is {result.on ? "on" : "off"}.</p>
            <p>
              Now run Check permissions and then Lock down on this server.{" "}
              {result.on
                ? "That gives the students their rights and turns off their old accounts. Until then they can sign in, but see nothing. New team members get an account by themselves the first time they sign in."
                : "That gives the students Proxmox passwords again, shown once for you to hand out."}
            </p>
          </div>
        ) : (
          <form
            id="one-login"
            className="min-w-0 space-y-3 text-sm"
            onSubmit={(e) => {
              e.preventDefault();
              void save();
            }}
          >
            <p>
              {turnOff
                ? "Students will need a Proxmox password again to get in."
                : "Students on the team click their server's link in ForgeRange and are signed in. Teachers keep using their own Proxmox login, and so does root."}
            </p>
            {!turnOff && (
              <p>
                Students will sign in at <b>{window.location.origin}</b>, the address you are using now. If they open
                ForgeRange at another one, open this page there first. Otherwise they have to log in twice.
              </p>
            )}
            {result?.error && (
              <div role="alert" className="space-y-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2">
                <p>The server could not use ForgeRange to sign in, so one login is still off. It said:</p>
                <p className="break-words">{result.error}</p>
                <p>
                  Most often the server doesn&apos;t trust the range&apos;s certificate yet. Run this once as root in
                  the shell of{" "}
                  <b>
                    {server.name} ({server.address})
                  </b>
                  , not on another server. The fingerprint it prints must match the one on this site&apos;s /trust/
                  page. Then try again:
                </p>
                <code className="block break-all text-xs">{result.command}</code>
              </div>
            )}
            <div className="space-y-1">
              <p>{server.address} presents this certificate (SHA-256):</p>
              <code className="block break-all text-xs">{fingerprint || "Reading…"}</code>
              <p className="text-muted-foreground">
                Check it matches the server&apos;s own page (the node, then System, then Certificates) before you type
                the password.
              </p>
            </div>
            <div className="space-y-1">
              <Label htmlFor="ol-user">Proxmox login</Label>
              <Input id="ol-user" value={username} onChange={(e) => setUsername(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ol-pw">Password</Label>
              <Input
                id="ol-pw"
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
          <div role="alert" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
            {error}
          </div>
        )}

        <DialogFooter>
          {done ? (
            <Button onClick={() => onClose(true)}>Close</Button>
          ) : (
            <Button type="submit" form="one-login" disabled={busy || !fingerprint || !password || !username.trim()}>
              {busy ? "Working…" : turnOff ? "Turn it off" : "The certificate matches: turn it on"}
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
