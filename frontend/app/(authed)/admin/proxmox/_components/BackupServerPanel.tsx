"use client";

// The Proxmox Backup Server. It carries the practice lab templates from one
// practice server to the next, and holds the nightly backups of the teams'
// servers. Connect: IP and root password typed once,
// ForgeRange makes its own user and API token there (the password is never
// stored, nobody copies a secret). "Enter by hand" keeps the old way: a token
// made on the backup server and pasted here. The secret is stored encrypted
// and never shown again.

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { BackupServerInfo, BackupServerLook } from "@/lib/api/practiceServers";
import { BackupServerUsagePanel } from "./BackupServerUsagePanel";

const NEW = "__new__";

function size(bytes: number): string {
  const gb = bytes / 1024 ** 3;
  return gb >= 1000 ? `${(gb / 1024).toFixed(1)} TB` : `${Math.round(gb)} GB`;
}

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
  const [look, setLook] = useState<BackupServerLook | null>(null);
  const [choice, setChoice] = useState("");           // a datastore name, or NEW
  const [newName, setNewName] = useState("forgerange");
  const [newKind, setNewKind] = useState<"folder" | "disk">("folder");
  const [newPath, setNewPath] = useState("");
  const [newDisk, setNewDisk] = useState("");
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
    setLook(null);
    setChoice("");
    setNewName("forgerange");
    setNewKind("folder");
    setNewPath("");
    setNewDisk("");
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

  function login() {
    return { ip: server.trim(), port: Number(port), username: rootUser.trim(), password, fingerprint };
  }

  async function lookAtServer() {
    setError(null);
    setBusy(true);
    try {
      const found = await api.inspectBackupServer(login());
      setLook(found);
      // One datastore: use it. None: make one. More: let the admin pick.
      setChoice(found.datastores.length === 1 ? found.datastores[0] : found.datastores.length === 0 ? NEW : "");
      if (found.disks.length > 0) setNewDisk(found.disks[0].name);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not log in to the backup server");
    } finally {
      setBusy(false);
    }
  }

  async function connect() {
    setError(null);
    setBusy(true);
    try {
      const making = choice === NEW;
      const result = await api.connectBackupServer({
        ...login(),
        ...(making
          ? {
              create: {
                name: newName.trim(),
                kind: newKind,
                ...(newKind === "folder" && newPath.trim() ? { path: newPath.trim() } : {}),
                ...(newKind === "disk" ? { disk: newDisk } : {}),
              },
            }
          : { datastore: choice }),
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
    <Button size="sm" disabled={!server.trim()} onClick={() => void readCertificate()}>
      Step 1: Read its certificate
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
      {mode === "view" && info?.configured && !info.teams_ready && (
        <p>
          The teams&apos; servers aren&apos;t backed up here yet. Press <b>Connect again</b> once, then run Lock down on each
          team&apos;s server.
        </p>
      )}
      {mode === "view" && info?.configured && <BackupServerUsagePanel key={info.updated_at} />}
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
            Type the backup server&apos;s root login once. ForgeRange looks at it, makes a datastore if you want one, makes its
            own two logins there (one for the practice templates, one for the teams&apos; backups), and keeps their secrets. The password is not stored.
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
          </div>
          {certificate}
          {!look ? (
            <div className="flex gap-2">
              <Button size="sm" disabled={!fingerprint || !password || busy} onClick={() => void lookAtServer()}>
                {busy ? "Logging in…" : "Step 2: The certificate matches, log in"}
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setMode("view")}>
                Cancel
              </Button>
              {!busy && (!fingerprint || !password) && (
                <span className="self-center text-xs text-muted-foreground">
                  {!fingerprint ? "First click Step 1: Read its certificate." : "Type the root password."}
                </span>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <fieldset className="space-y-2">
                <legend className="font-medium">Datastore (where the backups go)</legend>
                {look.datastores.map((store) => (
                  <label key={store} className="flex items-center gap-2">
                    <input type="radio" name="pbs-choice" checked={choice === store} onChange={() => setChoice(store)} />
                    Use <span className="font-mono">{store}</span>
                  </label>
                ))}
                <label className="flex items-center gap-2">
                  <input type="radio" name="pbs-choice" checked={choice === NEW} onChange={() => setChoice(NEW)} />
                  Make a new datastore
                </label>
              </fieldset>

              {choice === NEW && (
                <div className="space-y-3 rounded-md border px-3 py-3">
                  <div className="space-y-1">
                    <Label htmlFor="pbs-new-name">Name</Label>
                    <Input id="pbs-new-name" value={newName} onChange={(e) => setNewName(e.target.value)} />
                  </div>
                  <label className="flex items-start gap-2">
                    <input type="radio" name="pbs-kind" checked={newKind === "folder"} onChange={() => setNewKind("folder")} className="mt-1" />
                    <span>
                      A folder on a disk it already uses
                      <span className="block text-xs text-muted-foreground">Nothing is erased. Fine for templates.</span>
                    </span>
                  </label>
                  {newKind === "folder" && (
                    <div className="space-y-1 pl-6">
                      <Label htmlFor="pbs-new-path">Folder</Label>
                      <Input
                        id="pbs-new-path"
                        value={newPath}
                        onChange={(e) => setNewPath(e.target.value)}
                        placeholder={`/mnt/datastore/${newName.trim() || "forgerange"}`}
                      />
                    </div>
                  )}
                  <label className="flex items-start gap-2">
                    <input
                      type="radio"
                      name="pbs-kind"
                      disabled={look.disks.length === 0}
                      checked={newKind === "disk"}
                      onChange={() => setNewKind("disk")}
                      className="mt-1"
                    />
                    <span className={look.disks.length === 0 ? "text-muted-foreground" : ""}>
                      A whole empty disk
                      <span className="block text-xs text-muted-foreground">
                        {look.disks.length === 0
                          ? "This server has no empty disk."
                          : "ForgeRange formats it (ext4) and mounts it. Only disks with nothing on them are listed."}
                      </span>
                    </span>
                  </label>
                  {newKind === "disk" && (
                    <div className="space-y-1 pl-6">
                      {look.disks.map((d) => (
                        <label key={d.name} className="flex items-center gap-2">
                          <input type="radio" name="pbs-disk" checked={newDisk === d.name} onChange={() => setNewDisk(d.name)} />
                          <span className="font-mono">{d.name}</span> {size(d.size)} {d.type} {d.model}
                        </label>
                      ))}
                      <p className="text-xs text-destructive">Everything on the disk you pick is erased.</p>
                    </div>
                  )}
                </div>
              )}

              <div className="flex gap-2">
                <Button size="sm" disabled={!choice || busy || (choice === NEW && !newName.trim())} onClick={() => void connect()}>
                  {busy ? "Working…" : choice === NEW ? "Make the datastore and connect" : "Connect"}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setMode("view")}>
                  Cancel
                </Button>
              </div>
              <p className="text-xs text-muted-foreground">Proxmox Backup Server {look.version}</p>
            </div>
          )}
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
