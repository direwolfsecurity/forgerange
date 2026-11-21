"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { api } from "@/lib/api";
import type { ProxmoxNode } from "@/lib/types";

export function NodeFormDialog({
  open,
  onOpenChange,
  editing,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editing: ProxmoxNode | null;
  onSaved: () => void;
}) {
  const [name, setName] = useState("");
  const [ip, setIp] = useState("");
  const [apiUrl, setApiUrl] = useState("");
  const [username, setUsername] = useState("root@pam");
  const [password, setPassword] = useState("");
  const [maxSessions, setMaxSessions] = useState("6");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setPassword("");
    setName(editing?.name ?? "");
    setIp(editing?.ip_address ?? "");
    setApiUrl(editing?.api_url ?? "");
    setUsername(editing?.username ?? "root@pam");
    setMaxSessions(String(editing?.max_concurrent_sessions ?? 6));
  }, [open, editing]);

  async function save() {
    setError(null);

    const max = Number(maxSessions);
    if (!Number.isInteger(max) || max < 1 || max > 200) {
      setError("Max concurrent sessions must be a whole number from 1 to 200.");
      return;
    }
    if (!ip.trim() || !apiUrl.trim() || !username.trim()) {
      setError("IP address, API URL and username are required.");
      return;
    }
    if (!editing && !password) {
      setError("A password is required for a new node.");
      return;
    }

    setSaving(true);
    try {
      const body = {
        name: name.trim() || null,
        ip_address: ip.trim(),
        api_url: apiUrl.trim(),
        username: username.trim(),
        max_concurrent_sessions: max,
      };
      if (editing) {
        await api.updateProxmoxNode(editing.id, {
          ...body,
          // Blank keeps the stored password.
          ...(password ? { password } : {}),
        });
      } else {
        await api.createProxmoxNode({ ...body, password });
      }
      onOpenChange(false);
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {editing ? "Edit Proxmox node" : "Add Proxmox node"}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-3">
          <div className="space-y-1">
            <Label htmlFor="px-name">Name</Label>
            <Input id="px-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="classroom-pve1" />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-ip">IP address</Label>
            <Input id="px-ip" value={ip} onChange={(e) => setIp(e.target.value)} placeholder="192.168.100.71" />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-url">API URL</Label>
            <Input id="px-url" value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} placeholder="https://192.168.100.71:8006/api2/json" />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-user">Username</Label>
            <Input id="px-user" value={username} onChange={(e) => setUsername(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-pw">Password</Label>
            <Input
              id="px-pw"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={editing ? "Leave blank to keep the current password" : ""}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-max">Max concurrent sessions</Label>
            <Input id="px-max" inputMode="numeric" value={maxSessions} onChange={(e) => setMaxSessions(e.target.value)} />
          </div>

          {error && (
            <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
              {error}
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={save} disabled={saving}>
            {saving ? "Saving…" : "Save"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
