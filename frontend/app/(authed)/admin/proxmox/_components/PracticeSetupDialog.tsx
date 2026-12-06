"use client";

// Set up a practice server: the IP, a look at its certificate, then the root
// password once. ForgeRange does the rest over the Proxmox API and shows each
// step. The password goes to the backend for this setup only and is never saved.

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { SetupJob } from "@/lib/api/practiceServers";

type Step = "address" | "login" | "running";

export function PracticeSetupDialog({
  open,
  onOpenChange,
  onDone,
  backupConfigured,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDone: () => void;
  backupConfigured: boolean;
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
    setIp("");
    setName("");
    setFingerprint("");
    setUsername("root@pam");
    setPassword("");
    setJob(null);
    setError(null);
  }, [open]);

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

  async function readCertificate() {
    setBusy(true);
    setError(null);
    try {
      const res = await api.readFingerprint(ip.trim());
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
          <DialogTitle>Set up a practice server</DialogTitle>
        </DialogHeader>

        {step === "address" && (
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
              <p>{ip} presents this certificate (SHA-256):</p>
              <code className="block break-all text-xs">{fingerprint}</code>
              <p className="text-muted-foreground">
                Check it matches the server&apos;s own page (the node, then System, then Certificates) before you
                type the password. ForgeRange pins it.
              </p>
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
                Ready. It is in the list as a practice server.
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
          {step === "address" && (
            <Button disabled={busy || !ip.trim()} onClick={() => void readCertificate()}>
              Next
            </Button>
          )}
          {step === "login" && (
            <>
              <Button variant="ghost" onClick={() => setStep("address")}>
                Back
              </Button>
              <Button disabled={busy || !password || !username.trim()} onClick={() => void start()}>
                The certificate matches: set it up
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
