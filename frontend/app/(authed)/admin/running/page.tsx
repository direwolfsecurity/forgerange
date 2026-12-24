"use client";

// Range > Running now: what every server is doing right now.
// - one card per server: labs against its limit, CPU, memory, disk
// - every lab that is not over yet: who, which lab, where, time left,
//   with Kali screen, 30 more minutes and Stop
// - range sessions that are not over yet
// - the background services, and (folded) everything Proxmox reports
// Refreshes itself every 10 seconds (app/routes/operations.py).

import { useCallback, useEffect, useMemo, useState } from "react";
import { MonitorPlay, Plus, RefreshCw, Square } from "lucide-react";

import { api } from "@/lib/api";
import type { Host } from "@/lib/api/infrastructure";
import type { Running, RunningLab, RunningServer } from "@/lib/api/operations";
import type { ProxmoxNode } from "@/lib/types";
import { ROLE_LABEL } from "@/lib/proxmox/roles";
import { useAppShell } from "@/components/shell/AppShellContext";
import { canOperateRange } from "@/lib/capabilities/infrastructure";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { KaliConsole } from "@/components/practice/KaliConsole";
import { cn } from "@/lib/utils";
import { ServicesPanel } from "../proxmox/_components/ServicesPanel";
import { LiveInventory } from "../proxmox/_components/LiveInventory";

const REFRESH_MS = 10_000;
const HOST_REFRESH_MS = 30_000;

function gb(bytes: number | null | undefined): string {
  if (bytes == null) return "?";
  return `${(bytes / 1024 ** 3).toFixed(bytes >= 100 * 1024 ** 3 ? 0 : 1)} GB`;
}

function clock(iso: string | null): string {
  return iso ? new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "";
}

function timeLeft(expires: string | null, now: number): string {
  if (!expires) return "";
  const s = Math.round((new Date(expires).getTime() - now) / 1000);
  if (s <= 0) return "time is up";
  const m = Math.floor(s / 60);
  return m >= 1 ? `${m} min left` : `${s} s left`;
}

function Bar({ label, used, total, text }: { label: string; used: number; total: number; text: string }) {
  const pct = total > 0 ? Math.min(100, Math.round((used / total) * 100)) : 0;
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs">
        <span className="text-muted-foreground">{label}</span>
        <span>{text}</span>
      </div>
      <div className="h-1.5 rounded-full bg-muted" role="meter" aria-label={label} aria-valuenow={pct}>
        <div
          className={cn("h-1.5 rounded-full", pct >= 90 ? "bg-destructive" : pct >= 75 ? "bg-amber-500" : "bg-sky-500")}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function ServerCard({
  server,
  busy,
  onStopAll,
}: {
  server: RunningServer;
  busy: boolean;
  onStopAll: () => void;
}) {
  const [host, setHost] = useState<Host | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let gone = false;
    async function read() {
      try {
        const h = await api.getHost(server.id);
        if (!gone) {
          setHost(h);
          setProblem(null);
        }
      } catch (err) {
        if (!gone) setProblem(err instanceof Error ? err.message : "Could not read the server");
      }
    }
    void read();
    const timer = window.setInterval(() => void read(), HOST_REFRESH_MS);
    return () => {
      gone = true;
      window.clearInterval(timer);
    };
  }, [server.id]);

  // The disk the lab machines live on: the fullest active storage that holds VM disks.
  const disk = useMemo(() => {
    const disks = (host?.storage ?? []).filter(
      (s) => s.active && s.total && (s.content.includes("images") || s.content.includes("rootdir")),
    );
    return disks.sort((a, b) => (b.used ?? 0) / (b.total ?? 1) - (a.used ?? 0) / (a.total ?? 1))[0];
  }, [host]);

  const active = server.labs_running + server.labs_starting + server.labs_stopping;
  const memUsed = host?.mem_used ?? 0;
  const memTotal = host?.mem_total ?? 0;

  return (
    <div className="rounded-md border p-4 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="font-semibold">{server.name}</div>
          <div className="text-xs text-muted-foreground">
            {server.ip} · {ROLE_LABEL[server.role] ?? server.role}
          </div>
        </div>
        {server.practice && active > 0 && (
          <Button variant="outline" size="sm" disabled={busy} onClick={onStopAll} title="Stop every lab on this server">
            <Square className="w-3.5 h-3.5 mr-1" /> Stop all
          </Button>
        )}
      </div>
      {server.practice ? (
        <Bar
          label="Labs"
          used={active}
          total={server.max_labs}
          text={`${server.labs_running} running${server.labs_starting ? `, ${server.labs_starting} starting` : ""}${
            server.labs_stopping ? `, ${server.labs_stopping} stopping` : ""
          } of ${server.max_labs}`}
        />
      ) : (
        <Bar
          label="Sessions"
          used={server.sessions}
          total={server.max_sessions}
          text={`${server.sessions} of ${server.max_sessions}`}
        />
      )}
      {host ? (
        <>
          <Bar
            label={`CPU${host.cpus ? ` (${host.cpus})` : ""}`}
            used={host.cpu_pct ?? 0}
            total={100}
            text={host.cpu_pct == null ? "?" : `${Math.round(host.cpu_pct)}%`}
          />
          <Bar label="Memory" used={memUsed} total={memTotal} text={`${gb(memUsed)} of ${gb(memTotal)}`} />
          {disk && (
            <Bar
              label={`Disk (${disk.name})`}
              used={disk.used ?? 0}
              total={disk.total ?? 0}
              text={`${gb(disk.used)} of ${gb(disk.total)}`}
            />
          )}
        </>
      ) : (
        <p className="text-xs text-muted-foreground">{problem ?? "Reading the server…"}</p>
      )}
      {host && problem && <p className="text-xs text-destructive">{problem}</p>}
    </div>
  );
}

const STATE_TEXT: Record<RunningLab["state"], string> = {
  queued: "waiting for a server",
  starting: "starting",
  running: "running",
  stopping: "stopping",
};

export default function RunningNowPage() {
  const { capabilities } = useAppShell();
  const allowed = canOperateRange(capabilities);

  const [data, setData] = useState<Running | null>(null);
  const [nodes, setNodes] = useState<ProxmoxNode[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [watching, setWatching] = useState<RunningLab | null>(null);
  const [showAll, setShowAll] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.getRunning());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read what is running");
    }
  }, []);

  useEffect(() => {
    if (!allowed) return;
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    return () => {
      window.clearInterval(timer);
      window.clearInterval(tick);
    };
  }, [allowed, load]);

  useEffect(() => {
    if (allowed && showAll && nodes.length === 0) {
      void api.listProxmoxNodes().then((n) => setNodes(n ?? [])).catch(() => setNodes([]));
    }
  }, [allowed, showAll, nodes.length]);

  async function act(key: string, job: () => Promise<unknown>, done: string) {
    setBusy(key);
    setError(null);
    setNotice(null);
    try {
      await job();
      setNotice(done);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work");
    } finally {
      setBusy(null);
    }
  }

  function stopLab(lab: RunningLab) {
    if (!window.confirm(`Stop ${lab.handle}'s lab "${lab.lab}"? Its machines are removed.`)) return;
    void act(lab.id, () => api.adminStopLab(lab.id), `Stopping ${lab.handle}'s lab.`);
  }

  function stopAll(server: RunningServer) {
    if (!window.confirm(`Stop every lab on ${server.name}? Their machines are removed.`)) return;
    void act(server.id, () => api.adminStopServerLabs(server.id), `Stopping every lab on ${server.name}.`);
  }

  if (!allowed) {
    return <div className="p-6 text-muted-foreground">Only platform admins can see this page.</div>;
  }

  const labs = data?.labs ?? [];
  const running = labs.filter((l) => l.state === "running").length;
  const starting = labs.filter((l) => l.state === "starting").length;
  const servers = (data?.servers ?? []).filter((s) => s.practice || s.sessions > 0);

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">Running now</h1>
          <p className="text-sm text-muted-foreground">
            {data
              ? `${running} lab${running === 1 ? "" : "s"} running, ${starting} starting, ${data.queued_labs} waiting for a server · ${
                  data.sessions.length
                } range session${data.sessions.length === 1 ? "" : "s"} · updated ${clock(data.at)}, refreshes every 10 seconds`
              : "Reading…"}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()}>
          <RefreshCw className="w-4 h-4 mr-1" /> Refresh
        </Button>
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}
      {notice && <p className="text-sm">{notice}</p>}

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Servers</h2>
        {servers.length === 0 ? (
          <p className="text-sm text-muted-foreground">No practice servers yet. Add one on Range › Servers.</p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {servers.map((s) => (
              <ServerCard key={s.id} server={s} busy={busy === s.id} onStopAll={() => stopAll(s)} />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Labs</h2>
        <div className="overflow-x-auto rounded-md border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left">
              <tr>
                <th className="px-3 py-2">Handle</th>
                <th className="px-3 py-2">Lab</th>
                <th className="px-3 py-2">Server</th>
                <th className="px-3 py-2">State</th>
                <th className="px-3 py-2">Started</th>
                <th className="px-3 py-2">Time left</th>
                <th className="px-3 py-2">Score</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {labs.map((lab) => (
                <tr key={lab.id} className="border-t align-top">
                  <td className="px-3 py-2 font-medium">{lab.handle}</td>
                  <td className="px-3 py-2">
                    {lab.lab} <span className="text-muted-foreground">· level {lab.level}</span>
                    {lab.environment !== "Instructions only" && (
                      <div className="text-xs text-muted-foreground">{lab.environment}</div>
                    )}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {lab.server ?? "—"}
                    {lab.bridge && <span className="text-muted-foreground"> · {lab.bridge}</span>}
                    {lab.machines.some((m) => m.vmid) && (
                      <div className="text-xs text-muted-foreground">
                        {lab.machines
                          .filter((m) => m.vmid)
                          .map((m) => `${m.id} ${m.vmid}`)
                          .join(", ")}
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <span className={cn(lab.state === "running" ? "" : "text-amber-500")}>{STATE_TEXT[lab.state]}</span>
                    {lab.state !== "running" && lab.progress && (
                      <div className="text-xs text-muted-foreground">{lab.progress}</div>
                    )}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">{clock(lab.ready_at ?? lab.created_at)}</td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {lab.state === "running" ? timeLeft(lab.expires_at, now) : ""}
                    {lab.extended && lab.state === "running" && (
                      <div className="text-xs text-muted-foreground">extended</div>
                    )}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {lab.state === "running" && lab.total_points > 0 && (
                      <>
                        {lab.score} of {lab.total_points}
                        <div className="text-xs text-muted-foreground">
                          {lab.answered} of {lab.questions} right · {lab.tries} tr{lab.tries === 1 ? "y" : "ies"}
                          {lab.hints ? ` · ${lab.hints} hint${lab.hints === 1 ? "" : "s"}` : ""}
                        </div>
                      </>
                    )}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex justify-end gap-1">
                      {lab.state === "running" && (
                        <>
                          <Button size="sm" variant="ghost" title="Open this lab's Kali screen" onClick={() => setWatching(lab)}>
                            <MonitorPlay className="w-4 h-4 mr-1" /> Kali
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={busy === lab.id}
                            title="Give this lab 30 more minutes"
                            onClick={() =>
                              void act(lab.id, () => api.adminExtendLab(lab.id), `${lab.handle}'s lab has 30 more minutes.`)
                            }
                          >
                            <Plus className="w-4 h-4 mr-1" /> 30 min
                          </Button>
                        </>
                      )}
                      {lab.state !== "stopping" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busy === lab.id || lab.stop_requested}
                          title="Stop this lab and remove its machines"
                          onClick={() => stopLab(lab)}
                        >
                          <Square className="w-4 h-4 mr-1" /> Stop
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {data && labs.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-3 py-4 text-center text-muted-foreground">
                    No labs running.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {data && data.sessions.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Range sessions</h2>
          <div className="overflow-x-auto rounded-md border">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-left">
                <tr>
                  <th className="px-3 py-2">Who</th>
                  <th className="px-3 py-2">Experience</th>
                  <th className="px-3 py-2">Server</th>
                  <th className="px-3 py-2">State</th>
                  <th className="px-3 py-2">Started</th>
                </tr>
              </thead>
              <tbody>
                {data.sessions.map((s) => (
                  <tr key={s.id} className="border-t">
                    <td className="px-3 py-2 font-medium">{s.handle}</td>
                    <td className="px-3 py-2">{s.experience}</td>
                    <td className="px-3 py-2">{s.server ?? "—"}</td>
                    <td className="px-3 py-2">{s.state}</td>
                    <td className="px-3 py-2">{clock(s.started_at ?? s.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Background services</h2>
        <ServicesPanel />
      </section>

      <section className="space-y-2">
        <button
          type="button"
          className="text-lg font-semibold hover:underline"
          aria-expanded={showAll}
          onClick={() => setShowAll((v) => !v)}
        >
          {showAll ? "▾" : "▸"} Everything on the servers
        </button>
        <p className="text-sm text-muted-foreground">
          Every machine and template Proxmox reports, read when you open this. Lab machines that no lab owns are
          removed by the lab service within a minute.
        </p>
        {showAll && <LiveInventory nodes={nodes} />}
      </section>

      <Dialog open={watching !== null} onOpenChange={(o) => !o && setWatching(null)}>
        <DialogContent className="max-w-[92vw] w-[92vw] sm:max-w-[92vw]">
          <DialogHeader>
            <DialogTitle>
              {watching ? `${watching.handle} · ${watching.lab}` : ""}
            </DialogTitle>
          </DialogHeader>
          <p className="text-xs text-muted-foreground -mt-2">
            You share this screen with the student: what you type, they see.
          </p>
          {watching && (
            <KaliConsole
              runId={watching.id}
              running
              open={api.openAdminConsole}
              className="h-[72vh] rounded-md border"
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
