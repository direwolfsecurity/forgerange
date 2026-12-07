"use client";

// The Proxmox Backup Server that carries the practice lab templates from one
// practice server to the next. Its token secret is stored encrypted and never
// shown again.

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { BackupServerInfo } from "@/lib/api/practiceServers";

export function BackupServerPanel({ onChange }: { onChange: (info: BackupServerInfo) => void }) {
  const [info, setInfo] = useState<BackupServerInfo | null>(null);
  const [editing, setEditing] = useState(false);
  const [server, setServer] = useState("");
  const [port, setPort] = useState("8007");
  const [datastore, setDatastore] = useState("");
  const [username, setUsername] = useState("forgerange@pbs!practice");
  const [secret, setSecret] = useState("");
  const [fingerprint, setFingerprint] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const next = await api.getBackupServer();
      setInfo(next);
      onChange(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the backup server");
    }
  }, [onChange]);

  useEffect(() => {
    void load();
  }, [load]);

  function edit() {
    setServer(info?.server ?? "");
    setPort(String(info?.port ?? 8007));
    setDatastore(info?.datastore ?? "");
    setUsername(info?.username ?? "forgerange@pbs!practice");
    setSecret("");
    setFingerprint("");
    setError(null);
    setEditing(true);
  }

  async function readCertificate() {
    setError(null);
    try {
      setFingerprint((await api.readFingerprint(server.trim(), Number(port))).fingerprint);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the backup server");
    }
  }

  async function save() {
    setError(null);
    try {
      await api.saveBackupServer({
        server: server.trim(),
        port: Number(port),
        datastore: datastore.trim(),
        username: username.trim(),
        ...(secret ? { secret } : {}),
        fingerprint,
      });
      setEditing(false);
      setSecret("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    }
  }

  return (
    <div className="space-y-3 rounded-md border px-4 py-3 text-sm">
      {!editing && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p>
            {info?.configured
              ? `${info.server}:${info.port}, datastore ${info.datastore}, token ${info.username}`
              : "Not set. Without it, each practice server needs build-templates.sh run on it."}
          </p>
          <Button size="sm" variant="outline" onClick={edit}>
            {info?.configured ? "Change" : "Set backup server"}
          </Button>
        </div>
      )}
      {editing && (
        <div className="space-y-3">
          <p className="text-xs text-muted-foreground">
            On the backup server: make an API token (Configuration, Access Control, API Token) and give it the
            DatastoreBackup role on one datastore. ForgeRange backs the templates up there from a practice server
            that has them, and restores them onto new ones.
          </p>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label htmlFor="pbs-server">IP address</Label>
              <Input id="pbs-server" value={server} onChange={(e) => setServer(e.target.value)} placeholder="10.10.35.7" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="pbs-port">Port</Label>
              <Input id="pbs-port" inputMode="numeric" value={port} onChange={(e) => setPort(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="pbs-store">Datastore</Label>
              <Input id="pbs-store" value={datastore} onChange={(e) => setDatastore(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="pbs-user">Token id</Label>
              <Input id="pbs-user" value={username} onChange={(e) => setUsername(e.target.value)} />
            </div>
          </div>
          <div className="space-y-1">
            <Label htmlFor="pbs-secret">Token secret</Label>
            <Input
              id="pbs-secret"
              type="password"
              autoComplete="new-password"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              placeholder={info?.configured ? "Leave blank to keep the current secret" : ""}
            />
          </div>
          {fingerprint ? (
            <div className="space-y-1">
              <p>It presents this certificate (SHA-256). Check it against the backup server&apos;s Dashboard, Show Fingerprint:</p>
              <code className="block break-all text-xs">{fingerprint}</code>
            </div>
          ) : (
            <Button size="sm" variant="outline" disabled={!server.trim()} onClick={() => void readCertificate()}>
              Read its certificate
            </Button>
          )}
          <div className="flex gap-2">
            <Button size="sm" disabled={!fingerprint || !datastore.trim()} onClick={() => void save()}>
              The certificate matches: save
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
      {error && <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2">{error}</div>}
    </div>
  );
}
