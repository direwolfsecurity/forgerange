"use client";

// The Proxmox Backup Server that carries the practice lab templates from one
// practice server to the next. Connect: IP and root password typed once,
// ForgeRange makes its own user and API token there (the password is never
// stored, nobody copies a secret). "Enter by hand" keeps the old way: a token
// made on the backup server and pasted here. The secret is stored encrypted
// and never shown again.

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { BackupServerInfo } from "@/lib/api/practiceServers";

export function BackupServerPanel({ onChange }: { onChange: (info: BackupServerInfo) => void }) {
  const [info, setInfo] = useState<BackupServerInfo | null>(null);
  const [mode, setMode] = useState<"view" | "connect" | "byhand">("view");
  const [server, setServer] = useState("");
  const [port, setPort] = useState("8007");
  const [datastore, setDatastore] = useState("");
  const [username, setUsername] = useState("forgerange@pbs!practice");
  const [rootUser, setRootUser] = useState("root@pam");
  const [password, setPassword] = useState("");
  const [secret, setSecret] = useState("");
  const [fingerprint, setFingerprint] = useState("");
  const [busy, setBusy] = useState(false);
  const [lines, setLines] = useState<string[]>([]);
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

  function start(next: "connect" | "byhand") {
    setServer(info?.server ?? "");
    setPort(String(info?.port ?? 8007));
    setDatastore(info?.datastore ?? "");
    setUsername(info?.username ?? "forgerange@pbs!practice");
    setRootUser("root@pam");
    setPassword("");
    setSecret("");
    setFingerprint("");
    setLines([]);
    setError(null);
    setMode(next);
  }

  async function readCertificate() {
    setError(null);
    try {
      setFingerprint((await api.readFingerprint(server.trim(), Number(port))).fingerprint);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the backup server");
    }
  }

  async function connect() {
    setError(null);
    setBusy(true);
    try {
      const result = await api.connectBackupServer({
        ip: server.trim(),
        port: Number(port),
        username: rootUser.trim(),
        password,
        fingerprint,
        ...(datastore.trim() ? { datastore: datastore.trim() } : {}),
      });
      setPassword("");
      setLines(result.lines);
      setMode("view");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not connect");
    } finally {
      setBusy(false);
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
      setMode("view");
      setSecret("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
    }
  }

  const certificate = fingerprint ? (
    <div className="space-y-1">
      <p>It presents this certificate (SHA-256). Check it against the backup server&apos;s Dashboard, Show Fingerprint:</p>
      <code className="block break-all text-xs">{fingerprint}</code>
    </div>
  ) : (
    <Button size="sm" variant="outline" disabled={!server.trim()} onClick={() => void readCertificate()}>
      Read its certificate
    </Button>
  );

  const addressFields = (
    <>
      <div className="space-y-1">
        <Label htmlFor="pbs-server">IP address</Label>
        <Input id="pbs-server" value={server} onChange={(e) => { setServer(e.target.value); setFingerprint(""); }} placeholder="10.10.35.7" />
      </div>
      <div className="space-y-1">
        <Label htmlFor="pbs-port">Port</Label>
        <Input id="pbs-port" inputMode="numeric" value={port} onChange={(e) => { setPort(e.target.value); setFingerprint(""); }} />
      </div>
    </>
  );

  return (
    <div className="space-y-3 rounded-md border px-4 py-3 text-sm">
      {mode === "view" && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p>
            {info?.configured
              ? `${info.server}:${info.port}, datastore ${info.datastore}, token ${info.username}`
              : "Not set. Without it, each practice server needs build-templates.sh run on it."}
          </p>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" onClick={() => start("connect")}>
              {info?.configured ? "Connect again" : "Connect backup server"}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => start("byhand")}>
              Enter by hand
            </Button>
          </div>
        </div>
      )}
      {mode === "view" && lines.length > 0 && (
        <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted-foreground">
          {lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}

      {mode === "connect" && (
        <div className="space-y-3">
          <p className="text-xs text-muted-foreground">
            Type the backup server&apos;s root login once. ForgeRange makes its own user and API token there, lets it back up
            and restore on the datastore, and keeps the token secret. The password is not stored.
          </p>
          <div className="grid grid-cols-2 gap-3">
            {addressFields}
            <div className="space-y-1">
              <Label htmlFor="pbs-root">Username</Label>
              <Input id="pbs-root" value={rootUser} onChange={(e) => setRootUser(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="pbs-pw">Password</Label>
              <Input id="pbs-pw" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div className="col-span-2 space-y-1">
              <Label htmlFor="pbs-store">Datastore</Label>
              <Input id="pbs-store" value={datastore} onChange={(e) => setDatastore(e.target.value)} placeholder="Leave blank if it has only one" />
            </div>
          </div>
          {certificate}
          <div className="flex gap-2">
            <Button size="sm" disabled={!fingerprint || !password || busy} onClick={() => void connect()}>
              {busy ? "Connecting…" : "The certificate matches: connect"}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setMode("view")}>
              Cancel
            </Button>
          </div>
        </div>
      )}

      {mode === "byhand" && (
        <div className="space-y-3">
          <p className="text-xs text-muted-foreground">
            On the backup server: make an API token (Configuration, Access Control, API Token) and give it the
            DatastoreBackup role on one datastore. Then type its details here.
          </p>
          <div className="grid grid-cols-2 gap-3">
            {addressFields}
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
          {certificate}
          <div className="flex gap-2">
            <Button size="sm" disabled={!fingerprint || !datastore.trim()} onClick={() => void save()}>
              The certificate matches: save
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setMode("view")}>
              Cancel
            </Button>
          </div>
        </div>
      )}
      {error && <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2">{error}</div>}
    </div>
  );
}
