"use client";

// Build a grey on a Proxmox host: the range repo's build-core.sh, run
// by ForgeRange over SSH with the host's root password typed once. First a
// test run (changes nothing), then the build. "Follow a build" watches a build
// that is already running there (after a ForgeRange restart, for example).
// The password goes to the backend for this build only and is never saved. The
// dialog keeps it until it closes, so a build can follow its test run.

import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import { SKIPPABLE_BOXES, type CoreBuildJob, type HostDrive, type HostDrives, type HostKey } from "@/lib/api/coreBuilds";

type Step = "address" | "login" | "options" | "running";

/** The mirror's disk. A drive must be bigger than this to hold it. */
const MIRROR_BYTES = 200 * 1024 ** 3;

function driveSize(bytes: number): string {
  return bytes >= 1e12 ? `${(bytes / 1e12).toFixed(1)} TB` : `${Math.round(bytes / 1e9)} GB`;
}

function usable(drive: HostDrive): boolean {
  return drive.state !== "used" && drive.bytes > MIRROR_BYTES;
}

function outcome(job: CoreBuildJob): string {
  if (job.state === "running") return job.step ? `running: ${job.step}` : "running";
  if (job.state === "failed") return "stopped";
  if (job.follow_only) return "followed to the end";
  if (job.test_mode) return "test run done";
  return job.checks_failed ? `built, ${job.checks_failed} check(s) failed` : "built, all checks passed";
}

export function GreyCoreBuildPanel() {
  const [builds, setBuilds] = useState<CoreBuildJob[]>([]);
  const [open, setOpen] = useState(false);
  const [followOnly, setFollowOnly] = useState(false);
  const [showJob, setShowJob] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setBuilds(await api.listCoreBuilds());
    } catch {
      setBuilds([]);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Builds a whole grey (names, certificates, the package and git mirrors, the portal, Grey control and the service checker) on one Proxmox server.
        To test one next to the live grey, tick &quot;This host stands in for the core switch&quot;. It then stays
        inside that server and can&apos;t clash with the live one.
      </p>
      <p className="text-sm text-muted-foreground">
        <strong>Only for a new or test server.</strong> Never use the one that holds the live grey: that one is run
        from <strong>Grey control</strong>.
      </p>
      <div className="flex gap-2">
        <Button onClick={() => { setFollowOnly(false); setShowJob(null); setOpen(true); }}>Build a grey…</Button>
        <Button variant="outline" onClick={() => { setFollowOnly(true); setShowJob(null); setOpen(true); }}>
          Follow a build
        </Button>
      </div>
      {builds.length > 0 && (
        <ul className="space-y-1 text-sm">
          {builds.map((b) => (
            <li key={b.id} className="flex items-center gap-3">
              <span className="font-mono">{b.ip}</span>
              <span>{b.follow_only ? "follow" : b.go ? "build" : "test run"}</span>
              <span className={b.state === "failed" ? "text-destructive" : "text-muted-foreground"}>{outcome(b)}</span>
              <span className="text-muted-foreground">{new Date(b.started_at).toLocaleString()}</span>
              <Button size="sm" variant="ghost" onClick={() => { setShowJob(b.id); setOpen(true); }}>
                Show
              </Button>
            </li>
          ))}
        </ul>
      )}
      <GreyCoreBuildDialog
        open={open}
        onOpenChange={(o) => { setOpen(o); if (!o) void load(); }}
        followOnly={followOnly}
        jobId={showJob}
        onStarted={() => void load()}
      />
    </div>
  );
}

function GreyCoreBuildDialog({
  open,
  onOpenChange,
  followOnly,
  jobId,
  onStarted,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  followOnly: boolean;
  /** Show this build instead of starting one. */
  jobId: string | null;
  onStarted: () => void;
}) {
  const [step, setStep] = useState<Step>("address");
  const [ip, setIp] = useState("");
  const [hostKey, setHostKey] = useState<HostKey | null>(null);
  const [username, setUsername] = useState("root");
  const [password, setPassword] = useState("");
  const [standalone, setStandalone] = useState(false);
  const [storage, setStorage] = useState("");
  const [skip, setSkip] = useState<string[]>([]);
  const [drives, setDrives] = useState<HostDrives | null>(null);
  const [dataDisk, setDataDisk] = useState("");
  const [erase, setErase] = useState(false);
  const [containerPassword, setContainerPassword] = useState("");
  const [job, setJob] = useState<CoreBuildJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setPassword("");
    setContainerPassword("");
    if (jobId) {
      setStep("running");
      void api.getCoreBuild(jobId).then(setJob).catch((err) => setError(err instanceof Error ? err.message : "Not found"));
      return;
    }
    setStep("address");
    setHostKey(null);
    setJob(null);
    setDrives(null);
    setDataDisk("");
    setErase(false);
  }, [open, jobId]);

  // Follow the build until it ends.
  useEffect(() => {
    if (!job || job.state !== "running") return;
    const timer = setInterval(async () => {
      try {
        setJob(await api.getCoreBuild(job.id));
      } catch (err) {
        setError(err instanceof Error ? err.message : "Lost track of the build");
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [job]);

  async function readKey() {
    setBusy(true);
    setError(null);
    try {
      setHostKey(await api.readHostKey(ip.trim()));
      setStep("login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the host");
    } finally {
      setBusy(false);
    }
  }

  async function readDrives() {
    if (!hostKey) return;
    setBusy(true);
    setError(null);
    setDataDisk("");
    setErase(false);
    try {
      setDrives(await api.readHostDrives({
        ip: ip.trim(), username: username.trim(), password, fingerprint: hostKey.fingerprint,
      }));
      setStep("options");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not look at the server");
    } finally {
      setBusy(false);
    }
  }

  // The mirror's big disk needs a drive only on a server without that storage.
  const needsDrive = !!drives && !drives.ready && !skip.includes("mirror") && !storage.trim();
  const choices = drives?.drives.filter(usable) ?? [];
  const drive = needsDrive ? choices.find((d) => d.device === dataDisk) : undefined;
  const driveMissing = needsDrive && choices.length > 0 && (!drive || (drive.state === "old" && !erase));

  async function start(go: boolean) {
    if (!hostKey) return;
    setBusy(true);
    setError(null);
    try {
      const { job_id } = await api.startCoreBuild({
        ip: ip.trim(),
        username: username.trim(),
        password,
        fingerprint: hostKey.fingerprint,
        go,
        standalone,
        storage: storage.trim() || undefined,
        data_disk: drive?.device,
        erase_disk: drive?.state === "old" && erase ? drive.serial : undefined,
        skip,
        container_password: go && containerPassword ? containerPassword : undefined,
        follow_only: followOnly,
      });
      if (go || followOnly) {
        setPassword("");
        setContainerPassword("");
      }
      setJob(await api.getCoreBuild(job_id));
      setStep("running");
      onStarted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the build");
    } finally {
      setBusy(false);
    }
  }

  function toggleSkip(box: string) {
    setSkip((s) => (s.includes(box) ? s.filter((b) => b !== box) : [...s, box]));
  }

  const title = jobId ? `Grey build on ${job?.ip ?? ""}` : followOnly ? "Follow a grey build" : "Build a grey";

  return (
    <Dialog open={open} onOpenChange={(o) => onOpenChange(o)}>
      <DialogContent className="max-w-3xl sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
        </DialogHeader>

        {step === "address" && (
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">
              {followOnly
                ? "The Proxmox host where a build was started. ForgeRange reads its log there."
                : "A Proxmox VE 8 or 9 host. ForgeRange logs in over SSH as root, copies the range repo there and runs build-core.sh. Every step is safe to run again."}
            </p>
            <div className="space-y-1">
              <Label htmlFor="cb-ip">IP address of the Proxmox host</Label>
              <Input id="cb-ip" value={ip} onChange={(e) => setIp(e.target.value)} placeholder="10.10.35.30" />
            </div>
          </div>
        )}

        {step === "login" && hostKey && (
          <div className="space-y-3 text-sm">
            <p>{ip} presents this SSH key ({hostKey.type}):</p>
            <code className="block break-all text-xs">{hostKey.fingerprint}</code>
            <p className="text-muted-foreground">
              Check it on the host first (its Shell, in the Proxmox page): <code>{hostKey.check_command}</code> must
              print the same. Then type the password.
            </p>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label htmlFor="cb-user">Login</Label>
                <Input id="cb-user" value={username} onChange={(e) => setUsername(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="cb-pw">Password</Label>
                <Input id="cb-pw" type="password" autoComplete="off" value={password}
                       onChange={(e) => setPassword(e.target.value)} />
              </div>
            </div>
            <p className="text-xs text-muted-foreground">
              Used for this build only, and kept in memory while ForgeRange follows it. Never saved.
            </p>
          </div>
        )}

        {step === "options" && drives && (
          <div className="max-h-[70vh] min-w-0 space-y-3 overflow-y-auto text-sm">
            {needsDrive && (
              <DrivePicker
                drives={drives}
                choices={choices}
                chosen={drive}
                onChoose={(device) => { setDataDisk(device); setErase(false); }}
                erase={erase}
                onErase={setErase}
              />
            )}
            {drives.ready && (
              <p className="text-muted-foreground">
                This server has a storage called {drives.storage}, so the mirror&apos;s big disk goes there.
              </p>
            )}
            <label className="flex items-start gap-2">
              <input type="checkbox" className="mt-1" checked={standalone}
                     onChange={(e) => setStandalone(e.target.checked)} />
              <span>
                This host stands in for the core switch (standalone-gateway.sh): a bridge with no network card,
                the GREY and WHITECELL gateways on the host, and NAT out its own network. For a server on its own
                (a rehearsal, a new server). Never on pve5, whose bridge is the trunk to the real core.
              </span>
            </label>
            <div className="space-y-1">
              <Label htmlFor="cb-storage">Storage for every new disk (optional)</Label>
              <Input id="cb-storage" value={storage} onChange={(e) => setStorage(e.target.value)}
                     placeholder="local-lvm (empty: what core.conf says)" />
            </div>
            <div className="space-y-1">
              <Label>Leave out</Label>
              <div className="flex flex-wrap gap-3">
                {SKIPPABLE_BOXES.map((box) => (
                  <label key={box} className="flex items-center gap-1">
                    <input type="checkbox" checked={skip.includes(box)} onChange={() => toggleSkip(box)} />
                    {box}
                  </label>
                ))}
              </div>
              <p className="text-xs text-muted-foreground">
                The mirror wants a 200 GB disk. Without it there is no git.lab and no package repo.
              </p>
            </div>
            <div className="space-y-1">
              <Label htmlFor="cb-ctpw">Root password for the new containers (optional, build only)</Label>
              <Input id="cb-ctpw" type="password" autoComplete="off" value={containerPassword}
                     onChange={(e) => setContainerPassword(e.target.value)}
                     placeholder="empty: no password (use pct enter ID)" />
            </div>
          </div>
        )}

        {step === "running" && job && (
          <div className="space-y-3">
            <ol className="flex flex-wrap gap-x-3 gap-y-1 text-xs" aria-label="build-core.sh steps">
              {job.steps.map((s) => {
                const done = job.steps_done.includes(s);
                const now = job.step === s;
                return (
                  <li key={s} className={now ? "font-semibold underline" : done ? "" : "text-muted-foreground"}>
                    {done ? "✓ " : now ? "▸ " : ""}
                    {s}
                  </li>
                );
              })}
            </ol>
            <pre className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-md border p-3 font-mono text-xs"
                 aria-live="polite">
              {(job.lines ?? []).join("\n")}
              {job.state === "running" ? "\nworking…" : ""}
            </pre>
            {job.state === "done" && (
              <p className="text-sm">
                {job.test_mode
                  ? "Test run done: nothing was changed. Read it, then build."
                  : job.follow_only
                  ? "The build on that host has ended."
                  : job.checks_failed
                  ? `Built, but ${job.checks_failed} check(s) failed, so the zero snapshot was not saved. Fix them and build again.`
                  : "Built. All checks passed."}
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
            <Button disabled={busy || !ip.trim()} onClick={() => void readKey()}>
              Next
            </Button>
          )}
          {step === "login" && (
            <>
              <Button variant="ghost" onClick={() => setStep("address")}>Back</Button>
              {followOnly ? (
                <Button disabled={busy || !password} onClick={() => void start(false)}>The key matches: follow</Button>
              ) : (
                <Button disabled={busy || !password} onClick={() => void readDrives()}>
                  {busy ? "Looking at the server…" : "The key matches: next"}
                </Button>
              )}
            </>
          )}
          {step === "options" && (
            <>
              <Button variant="ghost" onClick={() => setStep("login")}>Back</Button>
              <Button variant="outline" disabled={busy || driveMissing} onClick={() => void start(false)}>
                Test run (changes nothing)
              </Button>
              <Button variant={drive?.state === "old" ? "destructive" : "default"} disabled={busy || driveMissing}
                      onClick={() => void start(true)}>
                {drive?.state === "old" ? `Erase ${drive.device} and build` : "Build"}
              </Button>
            </>
          )}
          {step === "running" && job?.state !== "running" && (
            <>
              {drives && password && (
                <Button variant="outline" onClick={() => setStep("options")}>Back to the choices</Button>
              )}
              <Button onClick={() => onOpenChange(false)}>Close</Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

// Which spare drive holds the mirror's big disk. A drive with something on it
// needs a tick, because the build erases it.
function DrivePicker({
  drives,
  choices,
  chosen,
  onChoose,
  erase,
  onErase,
}: {
  drives: HostDrives;
  choices: HostDrive[];
  chosen: HostDrive | undefined;
  onChoose: (device: string) => void;
  erase: boolean;
  onErase: (erase: boolean) => void;
}) {
  return (
    <fieldset className="space-y-2 rounded-md border p-3">
      <legend className="px-1 font-medium">A drive for the mirror</legend>
      <p className="text-muted-foreground">
        {choices.length > 0
          ? `The mirror needs 200 GB on a storage called ${drives.storage}, and this server has none yet. Pick a spare drive and the build makes it.`
          : `This server has no spare drive for a storage called ${drives.storage}. The mirror goes on the installer's own storage if it has room.`}
      </p>
      {drives.drives.map((d) => (
        <label key={d.device} className={`flex items-start gap-2 ${usable(d) ? "" : "opacity-60"}`}>
          <input type="radio" name="cb-drive" className="mt-1" disabled={!usable(d)}
                 checked={chosen?.device === d.device} onChange={() => onChoose(d.device)} />
          <span>
            {d.device}, {driveSize(d.bytes)} {d.model}
            <span className="block text-xs text-muted-foreground">
              {d.serial !== d.device ? `Serial ${d.serial}: ` : ""}
              {d.state !== "used" && !usable(d) ? "too small" : d.note}
            </span>
          </span>
        </label>
      ))}
      {chosen?.state === "old" && (
        <label className="flex items-start gap-2 rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2">
          <input type="checkbox" className="mt-1" checked={erase} onChange={(e) => onErase(e.target.checked)} />
          <span>
            Erase everything on {chosen.device} ({chosen.model}, serial {chosen.serial}). This can&apos;t be undone.
          </span>
        </label>
      )}
    </fieldset>
  );
}
