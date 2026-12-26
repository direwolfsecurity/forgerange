"use client";

// A teacher opens a team's Proxmox server, or an admin one of the range's own
// servers, through ForgeRange. It asks for the
// password again, so a browser that was left open is not enough.

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { needsPhoneCode, plainError } from "@/lib/api/auth";

export function OpenAsInstructor({
  assetId,
  name,
  kind = "team",
  onClose,
}: {
  assetId: string;
  name: string;
  kind?: "team" | "staff" | "backup";
  onClose: () => void;
}) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [askCode, setAskCode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function open(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    // Opened during the click, or the browser blocks it as a pop-up.
    const tab = window.open("about:blank", "_blank");
    try {
      const { url } = await api.openAsInstructor(assetId, password, code);
      if (tab) {
        tab.opener = null;
        tab.location.replace(url);
        onClose();
      } else {
        window.location.assign(url);
      }
    } catch (err) {
      tab?.close();
      if (needsPhoneCode(err)) {
        if (askCode) setError(plainError(err, ""));
        setAskCode(true);
        setCode("");
      } else {
        setError(plainError(err, "Could not open the server"));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open onOpenChange={(o) => (o || busy ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Open {name} as instructor</DialogTitle>
        </DialogHeader>
        <form id="open-as-instructor" onSubmit={open} className="space-y-3 text-sm">
          <p>
            {kind === "backup"
              ? "You can see everything on it and download backups. Deleting backups and changing settings stay with root."
              : `You can open, start, stop and change every VM and container on it. Accounts, storage and the network stay with root${kind === "team" ? " and instructor@pve" : ""}.`}{" "}
            Each use is written in the log.
          </p>
          <div className="space-y-1">
            <Label htmlFor="oi-password">Your ForgeRange password</Label>
            <Input
              id="oi-password"
              type="password"
              autoComplete="current-password"
              autoFocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          {askCode && (
            <div className="space-y-1">
              <Label htmlFor="oi-code">Code from your phone</Label>
              <Input
                id="oi-code"
                autoComplete="one-time-code"
                autoFocus
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
            </div>
          )}
          {kind === "team" && (
            <p className="text-muted-foreground">
              A VM you make is hidden from the students, unless you put it in the pool <strong>team</strong>. Put it in
              the pool <strong>range</strong> and Lock down leaves it hidden too.
            </p>
          )}
          {error && (
            <p role="alert" className="text-destructive">
              {error}
            </p>
          )}
        </form>
        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form="open-as-instructor" disabled={busy || !password || (askCode && !code)}>
            {busy ? "Opening…" : kind === "backup" ? "Open it" : "Open Proxmox"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
