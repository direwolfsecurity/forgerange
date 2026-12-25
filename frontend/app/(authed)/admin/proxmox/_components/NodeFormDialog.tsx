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
import { NODE_ROLES, type NodeRole } from "@/lib/proxmox/roles";

// What range assets/white/practice-proxmox/setup.sh makes.
const PRACTICE_TOKEN_ID = "forgerange@pve!practice";
const PASSWORD_USER = "root@pam";

function apiUrlFor(ip: string): string {
  const host = ip.trim();
  if (!host) return "";
  return `https://${host.includes(":") ? `[${host}]` : host}:8006/api2/json`;
}

export function NodeFormDialog({
  open,
  onOpenChange,
  editing,
  startRole = null,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editing: ProxmoxNode | null;
  /** What a new server is for, when it was picked already. */
  startRole?: NodeRole | null;
  onSaved: () => void;
}) {
  const [name, setName] = useState("");
  const [ip, setIp] = useState("");
  const [apiUrl, setApiUrl] = useState("");
  // The API URL follows the IP address until someone types in it.
  const [apiUrlTyped, setApiUrlTyped] = useState(false);
  const [username, setUsername] = useState(PRACTICE_TOKEN_ID);
  const [password, setPassword] = useState("");
  const [maxSessions, setMaxSessions] = useState("6");
  const [role, setRole] = useState<NodeRole | null>(null);
  const practice = role === "practice";
  const [pool, setPool] = useState("practice");
  const [bridgeFirst, setBridgeFirst] = useState("1001");
  const [bridgeCount, setBridgeCount] = useState("20");
  const [maxLabs, setMaxLabs] = useState("7");
  const [maxStarting, setMaxStarting] = useState("2");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setPassword("");
    setName(editing?.name ?? "");
    setIp(editing?.ip_address ?? "");
    setApiUrl(editing?.api_url ?? "");
    setApiUrlTyped(!!editing && editing.api_url !== apiUrlFor(editing.ip_address ?? ""));
    // A new practice server is most often one made by setup.sh (its token); others log in as root.
    setUsername(editing?.username ?? PASSWORD_USER);
    setMaxSessions(String(editing?.max_concurrent_sessions ?? 6));
    // A new server: asked where it goes (no default).
    setRole(editing ? (editing.role ?? (editing.practice_labs ? "practice" : "infrastructure")) : startRole);
    setPool(editing?.practice_pool ?? "practice");
    setBridgeFirst(String(editing?.practice_bridge_first ?? 1001));
    setBridgeCount(String(editing?.practice_bridge_count ?? 20));
    setMaxLabs(String(editing?.practice_max_labs ?? 7));
    setMaxStarting(String(editing?.practice_max_starting ?? 2));
  }, [open, editing, startRole]);

  function changeIp(value: string) {
    setIp(value);
    if (!apiUrlTyped) setApiUrl(apiUrlFor(value));
  }

  function changeRole(next: NodeRole) {
    setRole(next);
    const on = next === "practice";
    // Swap the default login with it, but never a username someone typed.
    if (on && (username === PASSWORD_USER || !username.trim())) setUsername(PRACTICE_TOKEN_ID);
    if (!on && username === PRACTICE_TOKEN_ID) setUsername(PASSWORD_USER);
  }

  const tokenLogin = username.includes("!");

  async function save() {
    setError(null);

    const max = Number(maxSessions);
    if (!Number.isInteger(max) || max < 1 || max > 200) {
      setError("Max concurrent sessions must be a whole number from 1 to 200.");
      return;
    }
    if (!role) {
      setError("Pick where this server goes.");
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

    const whole = (text: string, low: number, high: number) => {
      const n = Number(text);
      return Number.isInteger(n) && n >= low && n <= high ? n : null;
    };
    const first = whole(bridgeFirst, 1, 9999);
    const count = whole(bridgeCount, 1, 99);
    const labs = whole(maxLabs, 0, 99);
    const starting = whole(maxStarting, 1, 20);
    if (practice && (first === null || count === null || labs === null || starting === null)) {
      setError("Practice settings: first bridge 1-9999, bridges 1-99, labs at once 0-99, booting at once 1-20.");
      return;
    }
    if (practice && !/^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$/.test(pool)) {
      setError("The practice pool name may use letters, digits, - and _.");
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
        role,
        practice_labs: practice,
        ...(practice
          ? {
              practice_pool: pool,
              practice_bridge_first: first!,
              practice_bridge_count: count!,
              practice_max_labs: labs!,
              practice_max_starting: starting!,
            }
          : {}),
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
            {editing ? "Edit Proxmox node" : "Add a server by hand"}
          </DialogTitle>
        </DialogHeader>

        <div className="space-y-3">
          <fieldset className="space-y-1">
            <legend className="text-sm font-medium">Where does this server go?</legend>
            <div className="grid grid-cols-2 gap-2" role="radiogroup">
              {NODE_ROLES.map((r) => (
                <label
                  key={r.value}
                  className={`cursor-pointer rounded-md border px-3 py-2 text-sm ${
                    role === r.value ? "border-primary bg-primary/10" : "hover:border-foreground/40"
                  }`}
                >
                  <input
                    type="radio"
                    name="px-role"
                    className="sr-only"
                    checked={role === r.value}
                    onChange={() => changeRole(r.value)}
                  />
                  <span className="font-medium">{r.label}</span>
                  <span className="block text-xs text-muted-foreground">{r.help}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <div className="space-y-1">
            <Label htmlFor="px-name">Name</Label>
            <Input id="px-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="classroom-pve1" />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-ip">IP address</Label>
            <Input id="px-ip" value={ip} onChange={(e) => changeIp(e.target.value)} placeholder="10.10.35.206" />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-url">API URL</Label>
            <Input
              id="px-url"
              value={apiUrl}
              onChange={(e) => {
                setApiUrl(e.target.value);
                setApiUrlTyped(true);
              }}
            />
            <p className="text-xs text-muted-foreground">Filled in from the IP address. Change it only if Proxmox is not on port 8006.</p>
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-user">Username</Label>
            <Input id="px-user" value={username} onChange={(e) => setUsername(e.target.value)} />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-pw">{tokenLogin ? "Token secret" : "Password"}</Label>
            <Input
              id="px-pw"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={
                editing
                  ? `Leave blank to keep the current ${tokenLogin ? "secret" : "password"}`
                  : tokenLogin
                    ? "The line setup.sh showed once"
                    : ""
              }
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="px-max">Max concurrent sessions</Label>
            <Input id="px-max" inputMode="numeric" value={maxSessions} onChange={(e) => setMaxSessions(e.target.value)} />
          </div>

          {practice && (
            <div className="space-y-3 rounded-md border px-3 py-3">
              <p className="text-xs text-muted-foreground">
                Made by the range repo&apos;s practice-proxmox setup.sh. The username is its API token
                ({PRACTICE_TOKEN_ID}) and the token secret goes in the box above.
              </p>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label htmlFor="px-pool">Pool</Label>
                  <Input id="px-pool" value={pool} onChange={(e) => setPool(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="px-bfirst">First bridge (vmbr…)</Label>
                  <Input id="px-bfirst" inputMode="numeric" value={bridgeFirst} onChange={(e) => setBridgeFirst(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="px-bcount">Bridges</Label>
                  <Input id="px-bcount" inputMode="numeric" value={bridgeCount} onChange={(e) => setBridgeCount(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="px-labs">Labs at once</Label>
                  <Input id="px-labs" inputMode="numeric" value={maxLabs} onChange={(e) => setMaxLabs(e.target.value)} />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="px-starting">Labs booting at once</Label>
                  <Input id="px-starting" inputMode="numeric" value={maxStarting} onChange={(e) => setMaxStarting(e.target.value)} />
                </div>
              </div>
            </div>
          )}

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
