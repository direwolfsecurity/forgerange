"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Bridges, Host } from "@/lib/api/infrastructure";
import type { ProxmoxNode } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { ChevronDown, ChevronRight, RefreshCw } from "lucide-react";
import { ROLE_LABEL, ROLE_ORDER, type NodeRole } from "@/lib/proxmox/roles";

const gb = (b: number | null) =>
  b == null ? "—" : `${(b / 1024 ** 3).toFixed(b < 10 * 1024 ** 3 ? 1 : 0)} GB`;
const pct = (used: number | null, total: number | null) =>
  used != null && total ? `${Math.round((used / total) * 100)}%` : "—";

function days(s: number | null) {
  if (s == null) return "—";
  const d = Math.floor(s / 86400);
  return d ? `${d}d ${Math.floor((s % 86400) / 3600)}h` : `${Math.floor(s / 3600)}h`;
}

function HostPanel({ node }: { node: ProxmoxNode }) {
  const [host, setHost] = useState<Host | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      setHost(await api.getHost(node.id));
    } catch (err) {
      setHost(null);
      setError(err instanceof Error ? err.message : "Failed to read from Proxmox");
    }
  }, [node.id]);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) {
    return (
      <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
        {error}
      </div>
    );
  }
  if (!host) return <div className="text-sm text-muted-foreground">Reading host…</div>;

  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-sm">
        <div className="rounded-md border p-3">
          <div className="text-muted-foreground">CPU</div>
          <div className="text-lg font-medium">{host.cpu_pct ?? "—"}%</div>
          <div className="text-xs text-muted-foreground">
            {host.cpus ?? "—"} threads · load {host.load.join(" ") || "—"}
          </div>
        </div>
        <div className="rounded-md border p-3">
          <div className="text-muted-foreground">Memory</div>
          <div className="text-lg font-medium">
            {gb(host.mem_available)} available
          </div>
          <div className="text-xs text-muted-foreground">
            {gb(host.mem_used)} used of {gb(host.mem_total)} (
            {pct(host.mem_used, host.mem_total)})
          </div>
        </div>
        <div className="rounded-md border p-3">
          <div className="text-muted-foreground">Session capacity</div>
          <div className="text-lg font-medium">{host.configured_capacity} at once</div>
          <div className="text-xs text-muted-foreground">
            Set by hand on the node. Not calculated from the figures here.
          </div>
        </div>
        <div className="rounded-md border p-3">
          <div className="text-muted-foreground">Proxmox</div>
          <div className="text-sm font-medium break-all">{host.pve_version ?? "—"}</div>
          <div className="text-xs text-muted-foreground">
            up {days(host.uptime_s)} · {host.kernel ?? ""}
          </div>
        </div>
      </div>

      <div className="rounded-md border overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="px-3 py-2 text-left">Storage</th>
              <th className="px-3 py-2 text-left">Type</th>
              <th className="px-3 py-2 text-left">Holds</th>
              <th className="px-3 py-2 text-right">Used</th>
              <th className="px-3 py-2 text-right">Total</th>
            </tr>
          </thead>
          <tbody>
            {host.storage.map((s) => (
              <tr key={s.name} className="border-t">
                <td className="px-3 py-2">
                  {s.name}
                  {!s.active && (
                    <span className="ml-1 text-xs text-muted-foreground">(inactive)</span>
                  )}
                </td>
                <td className="px-3 py-2 text-muted-foreground">{s.type ?? "—"}</td>
                <td className="px-3 py-2 text-muted-foreground">
                  {s.content.join(", ") || "—"}
                </td>
                <td className="px-3 py-2 text-right text-muted-foreground">
                  {gb(s.used)} ({pct(s.used, s.total)})
                </td>
                <td className="px-3 py-2 text-right text-muted-foreground">{gb(s.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function BridgePool({ node }: { node: ProxmoxNode }) {
  const [data, setData] = useState<Bridges | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setData(await api.getBridges(node.id));
      setError(null);
    } catch (err) {
      setData(null);
      setError(err instanceof Error ? err.message : "Failed to read from Proxmox");
    }
  }, [node.id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function act(fn: () => Promise<{ detail: string }>) {
    setBusy(true);
    setNotice(null);
    try {
      setNotice((await fn()).detail);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
    setBusy(false);
    await load();
  }

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-4">
        <p className="text-sm text-muted-foreground">
          Each running session holds one bridge from the pool. Adding a bridge
          here only registers one that already exists on the server; it never
          creates or changes bridges on the host. Bridges that carry the host&apos;s
          management address, or that a protected guest uses, cannot be added.
        </p>
        <Button variant="ghost" size="sm" onClick={() => void load()}>
          <RefreshCw className="w-4 h-4 mr-1" />
          Refresh
        </Button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm">
          {error}
        </div>
      )}
      {notice && <div className="rounded-md border px-3 py-2 text-sm">{notice}</div>}
      {data && !data.attachments_verified && (
        <div className="rounded-md border px-3 py-2 text-sm">
          A guest&apos;s config could not be read, so nothing can be added until
          what is attached to each bridge is known.
        </div>
      )}

      {data && (
        <div className="rounded-md border overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-muted/40">
              <tr>
                <th className="px-3 py-2 text-left">Bridge</th>
                <th className="px-3 py-2 text-left">Role</th>
                <th className="px-3 py-2 text-left">Attached guests</th>
                <th className="px-3 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {data.bridges.map((b) => (
                <tr key={b.name} className="border-t align-top">
                  <td className="px-3 py-2">
                    {b.name}
                    {!b.active && (
                      <span className="ml-1 text-xs text-muted-foreground">(down)</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {b.management
                      ? "management"
                      : b.in_pool
                        ? `session pool (${b.pool_state})`
                        : "not in pool"}
                    {b.warning && <div className="mt-1 text-xs">{b.warning}</div>}
                  </td>
                  <td className="px-3 py-2 text-muted-foreground">
                    {b.attached.length === 0
                      ? "—"
                      : b.attached
                          .map(
                            (a) =>
                              `${a.name ?? a.vmid}${a.template ? " [template]" : ""}${a.purpose ? ` [${a.purpose}]` : ""}`
                          )
                          .join(", ")}
                  </td>
                  <td className="px-3 py-2 text-right">
                    {b.in_pool && b.pool_id ? (
                      <div className="flex justify-end gap-2">
                        {b.pool_state === "allocated" && (
                          <Button
                            size="sm"
                            variant="ghost"
                            disabled={busy}
                            onClick={() => act(() => api.releaseBridge(b.pool_id!))}
                          >
                            Release
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busy || b.pool_state !== "available"}
                          title="Removes the pool record only; the bridge stays on the server"
                          onClick={() => act(() => api.removeBridge(b.pool_id!))}
                        >
                          Remove from pool
                        </Button>
                      </div>
                    ) : b.registrable ? (
                      <Button
                        size="sm"
                        disabled={busy}
                        onClick={() => act(() => api.registerBridge(node.id, b.name))}
                      >
                        Add to pool
                      </Button>
                    ) : (
                      <span className="text-xs text-muted-foreground">{b.reason}</span>
                    )}
                  </td>
                </tr>
              ))}
              {data.missing_on_server.map((m) => (
                <tr key={m.id} className="border-t">
                  <td className="px-3 py-2">{m.name}</td>
                  <td className="px-3 py-2 text-muted-foreground" colSpan={2}>
                    in the pool but not on the server ({m.state})
                  </td>
                  <td className="px-3 py-2 text-right">
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={busy || m.state !== "available"}
                      onClick={() => act(() => api.removeBridge(m.id))}
                    >
                      Remove from pool
                    </Button>
                  </td>
                </tr>
              ))}
              {data.bridges.length === 0 && data.missing_on_server.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-3 py-4 text-center text-muted-foreground">
                    No bridges.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/** One row per server, closed until opened, so the page stays short as servers are added.
 *  A closed server reads nothing from Proxmox. */
export function HostAndNetwork({ nodes }: { nodes: ProxmoxNode[] }) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  if (nodes.length === 0) return null;

  function toggle(id: string) {
    setOpen((now) => {
      const next = new Set(now);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  const ordered = ROLE_ORDER.flatMap((role) => nodes.filter((n) => roleOf(n) === role));
  return (
    <div className="divide-y rounded-md border">
      {ordered.map((n) => {
        const isOpen = open.has(n.id);
        const role = roleOf(n);
        return (
          <section key={n.id}>
            <button
              type="button"
              onClick={() => toggle(n.id)}
              aria-expanded={isOpen}
              className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-muted/30"
            >
              {isOpen ? <ChevronDown className="h-4 w-4" aria-hidden /> : <ChevronRight className="h-4 w-4" aria-hidden />}
              <span className="font-semibold">{n.name ?? n.ip_address}</span>
              <span className="text-sm text-muted-foreground">{n.ip_address}</span>
              <span className="ml-auto rounded-sm border px-2 py-0.5 text-xs text-muted-foreground">{ROLE_LABEL[role]}</span>
            </button>
            {isOpen && (
              <div className="space-y-4 px-3 pb-4 pt-1">
                <HostPanel node={n} />
                {role === "practice" ? (
                  <p className="text-sm text-muted-foreground">
                    Practice labs use bridges vmbr{n.practice_bridge_first} to vmbr
                    {n.practice_bridge_first + n.practice_bridge_count - 1} by themselves (pool {n.practice_pool}); they are
                    not in the session bridge pool.
                  </p>
                ) : (
                  <>
                    <h4 className="text-sm font-medium">Network bridges</h4>
                    <BridgePool node={n} />
                  </>
                )}
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}

function roleOf(n: ProxmoxNode): NodeRole {
  return n.role ?? (n.practice_labs ? "practice" : "infrastructure");
}
