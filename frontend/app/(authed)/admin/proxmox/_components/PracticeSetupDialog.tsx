"use client";

// Set up a practice server: the IP, a look at its certificate, then the root
// password once. ForgeRange does the rest over the Proxmox API and shows each
// step. The password goes to the backend for this setup only and is never saved.
//
// With `server`, it runs setup again on a server ForgeRange already has (from
// that server's row): the address is known, the certificate is read at once and
// compared with the pinned one, and the server's own lab settings are kept.

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { SetupJob } from "@/lib/api/practiceServers";
import type { ProxmoxNode } from "@/lib/types";

type Step = "address" | "login" | "running";

export function PracticeSetupDialog({
  open,
  onOpenChange,
  onDone,
  backupConfigured,
  server,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDone: () => void;
  backupConfigured: boolean;
  /** Run setup again on this server instead of a new one. */
  server?: ProxmoxNode | null;
}) {
  const [step, setStep] = useState<Step>("address");
  const [ip, setIp] = useState("");
  const [name, setName] = useState("");
  const [fingerprint, setFingerprint] = useState("");
  const [username, setUsername] = useState("root@pam");
  const [password, setPassword] = useState("");
  const [job, setJob] = useState<SetupJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setStep("address");
    setIp(server?.ip_address ?? "");
    setName(server?.name ?? "");
    setFingerprint("");
    setUsername("root@pam");
    setPassword("");
    setJob(null);
    setError(null);
    if (server) void readCertificate(server.ip_address);
    // readCertificate only uses its argument and setters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, server]);

  // Follow the setup until it ends.
  useEffect(() => {
    if (!job || job.state !== "running") return;
    const timer = setInterval(async () => {
      try {
        const next = await api.getPracticeSetup(job.id);
        setJob(next);
        if (next.state === "done") onDone();
      } catch (err) {
        setError(err instanceof Error ? err.message : "Lost track of the setup");
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [job, onDone]);

  async function readCertificate(address: string = ip) {
    setBusy(true);
    setError(null);
    try {
      const res = await api.readFingerprint(address.trim());
      setFingerprint(res.fingerprint);
      setStep("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the server");
    } finally {
      setBusy(false);
    }
  }

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const { job_id } = await api.startPracticeSetup({
        ip: ip.trim(),
        name: name.trim() || undefined,
        username: username.trim(),
        password,
        fingerprint,
        ...(server
          ? {
              bridge_first: server.practice_bridge_first,
              bridge_count: server.practice_bridge_count,
              max_labs: server.practice_max_labs,
              max_starting: server.practice_max_starting,
            }
          : {}),
      });
      setPassword("");
      setJob({ id: job_id, ip, state: "running", lines: [], error: null, node_id: null, templates: {} });
      setStep("running");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the setup");
    } finally {
      setBusy(false);
    }
  }

  const missing = job ? Object.values(job.templates).filter((t) => t === "missing").length : 0;

  return (
    <Dialog open={open} onOpenChange={(o) => (job?.state === "running" ? undefined : onOpenChange(o))}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{server ? `Run setup again: ${server.name ?? server.ip_address}` : "Set up a practice server"}</DialogTitle>
        </DialogHeader>

        {step === "address" && server && (
          <p className="text-sm text-muted-foreground">
            {busy ? `Reading ${server.ip_address}'s certificate…` : `Could not read ${server.ip_address}'s certificate.`}
          </p>
        )}

        {step === "address" && !server && (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              A freshly installed Proxmox VE 8 or 9 server, standalone (not in a cluster). ForgeRange makes its
              private lab bridges, its own login and the lab templates. Safe to run again on a server that is
              already set up.
            </p>
            <div className="space-y-1">
              <Label htmlFor="ps-ip">IP address</Label>
              <Input id="ps-ip" value={ip} onChange={(e) => setIp(e.target.value)} placeholder="10.10.35.210" />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ps-name">Name in ForgeRange (optional)</Label>
              <Input id="ps-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="its Proxmox node name" />
            </div>
          </div>
        )}

        {step === "login" && (
          <div className="space-y-3">
            <div className="space-y-1 text-sm">
              {server && (
                <p className="text-muted-foreground">
                  Runs every setup step again: anything missing is added, the login gets a fresh token, the backup
                  server is connected and the templates are backed up or restored. Labs keep running.
                </p>
              )}
              <p>{ip} presents this certificate (SHA-256):</p>
              <code className="block break-all text-xs">{fingerprint}</code>
              {server?.tls_fingerprint && server.tls_fingerprint === fingerprint ? (
                <p className="text-muted-foreground">It is the certificate ForgeRange already trusts for this server.</p>
              ) : server?.tls_fingerprint ? (
                <p className="text-destructive">
                  This is NOT the certificate ForgeRange trusts for this server. Check the server&apos;s own page (the
                  node, then System, then Certificates) before you type the password.
                </p>
              ) : (
                <p className="text-muted-foreground">
                  Check it matches the server&apos;s own page (the node, then System, then Certificates) before you
                  type the password. ForgeRange pins it.
                </p>
              )}
            </div>
            <div className="space-y-1">
              <Label htmlFor="ps-user">Proxmox login</Label>
              <Input id="ps-user" value={username} onChange={(e) => setUsername(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="ps-pw">Password</Label>
              <Input
                id="ps-pw"
                type="password"
                autoComplete="off"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <p className="text-xs text-muted-foreground">Used for this setup only. ForgeRange never saves it.</p>
            </div>
            {!backupConfigured && (
              <p className="text-xs text-muted-foreground">
                No backup server is set, so the lab templates can&apos;t be copied here. Set one under
                &quot;Practice templates backup server&quot; first, or build them on this server with
                build-templates.sh.
              </p>
            )}
          </div>
        )}

        {step === "running" && job && (
          <div className="space-y-2">
            <ol className="max-h-72 space-y-1 overflow-y-auto rounded-md border p-3 font-mono text-xs" aria-live="polite">
              {job.lines.map((line, i) => (
                <li key={i}>{line}</li>
              ))}
              {job.state === "running" && <li className="text-muted-foreground">working…</li>}
            </ol>
            {job.state === "done" && (
              <p className="text-sm">
                {server ? "Done." : "Ready. It is in the list as a practice server."}
                {missing > 0 && " The templates are still missing: see the lines above."}
              </p>
            )}
            {job.state === "failed" && (
              <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{job.error}</div>
            )}
          </div>
        )}

        {error && (
          <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">{error}</div>
        )}

        <DialogFooter>
          {step === "address" && !server && (
            <Button disabled={busy || !ip.trim()} onClick={() => void readCertificate()}>
              Next
            </Button>
          )}
          {step === "address" && server && !busy && (
            <Button onClick={() => void readCertificate(server.ip_address)}>Try again</Button>
          )}
          {step === "login" && (
            <>
              {!server && (
                <Button variant="ghost" onClick={() => setStep("address")}>
                  Back
                </Button>
              )}
              <Button disabled={busy || !password || !username.trim()} onClick={() => void start()}>
                {server ? "The certificate matches: run setup" : "The certificate matches: set it up"}
              </Button>
            </>
          )}
          {step === "running" && job?.state !== "running" && (
            <Button onClick={() => onOpenChange(false)}>Close</Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
